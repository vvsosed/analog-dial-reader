"""Thread-safe state shared between the capture thread and HTTP handlers.

Only immutable values cross the thread boundary: the small :class:`Reading`
record and already-encoded JPEG ``bytes``. The mutable camera frame (a numpy
array) never leaves the capture thread, which sidesteps both data races and
per-request copy costs.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

from ..config import CalibrationConfig, ConfigError

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reading:
    """The latest gauge reading, ready to serialise to JSON."""

    value: float | None
    angle: float | None  # degrees, math convention
    confidence: float | None
    stale: bool
    timestamp: float
    frame_seq: int

    def as_stale(self) -> Reading:
        """This reading once nothing is measuring it any more.

        Same shape as a frame without a confident needle: the value is carried
        forward, angle and confidence are dropped. ``timestamp`` and
        ``frame_seq`` are kept, so they still say when the gauge was last seen.
        """
        return replace(self, angle=None, confidence=None, stale=True)


_EMPTY_READING = Reading(
    value=None, angle=None, confidence=None, stale=True, timestamp=0.0, frame_seq=0
)


class GaugeState:
    """Latest frame + reading, published by the capture thread, read by HTTP."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._new_frame = threading.Condition(self._lock)
        self._reading: Reading = _EMPTY_READING
        self._jpeg: bytes | None = None  # latest raw frame, JPEG-encoded
        self._overlay_jpeg: bytes | None = None  # latest frame with overlay drawn
        self._frame_shape: tuple[int, int] | None = None  # (height, width) native
        self._seq = 0
        # Number of clients currently consuming the overlay stream. The capture
        # loop only pays for the overlay encode when at least one is watching.
        self._overlay_viewers = 0

    def publish(
        self,
        *,
        reading: Reading,
        jpeg: bytes,
        overlay_jpeg: bytes | None,
        shape: tuple[int, int],
    ) -> None:
        """Atomically swap in a new frame + reading and wake stream waiters."""
        with self._new_frame:
            self._reading = reading
            self._jpeg = jpeg
            self._overlay_jpeg = overlay_jpeg
            self._frame_shape = shape
            self._seq = reading.frame_seq
            self._new_frame.notify_all()

    def mark_stale(self) -> None:
        """Flag the current reading as stale because no frames are arriving
        (see :meth:`Reading.as_stale`). Stream waiters are not woken -- there
        is no new frame to show.
        """
        with self._lock:
            self._reading = self._reading.as_stale()

    def latest_reading(self) -> Reading:
        with self._lock:
            return self._reading

    def latest_jpeg(self, *, overlay: bool) -> bytes | None:
        with self._lock:
            return self._overlay_jpeg if overlay else self._jpeg

    def frame_shape(self) -> tuple[int, int] | None:
        with self._lock:
            return self._frame_shape

    def wait_for_frame(self, *, overlay: bool, timeout: float) -> bytes | None:
        """Block until the next frame is published; return its JPEG (or None)."""
        with self._new_frame:
            last = self._seq
            if not self._new_frame.wait_for(lambda: self._seq != last, timeout):
                return None
            return self._overlay_jpeg if overlay else self._jpeg

    # -- overlay viewer ref-counting --------------------------------------

    def add_overlay_viewer(self) -> None:
        with self._lock:
            self._overlay_viewers += 1

    def remove_overlay_viewer(self) -> None:
        with self._lock:
            self._overlay_viewers = max(0, self._overlay_viewers - 1)

    def overlay_wanted(self) -> bool:
        with self._lock:
            return self._overlay_viewers > 0


class ConfigStore:
    """Single source of truth for the current config + its on-disk location."""

    def __init__(
        self, config: CalibrationConfig | None, path: str | Path
    ) -> None:
        self._lock = threading.Lock()
        self._config = config
        self._path = Path(path)

    @classmethod
    def from_path(cls, path: str | Path) -> "ConfigStore":
        """Load the config at ``path`` if present and usable, else start empty.

        An unusable file must not keep the server from starting: the web UI is
        how the gauge gets recalibrated. The file is left untouched until a new
        calibration overwrites it.
        """
        path = Path(path)
        try:
            config = CalibrationConfig.load(path)
        except FileNotFoundError:
            config = None
        except ConfigError as exc:
            _log.warning("ignoring unusable calibration, starting uncalibrated: %s", exc)
            config = None
        return cls(config, path)

    @property
    def path(self) -> Path:
        return self._path

    def get(self) -> CalibrationConfig | None:
        with self._lock:
            return self._config

    def set(self, config: CalibrationConfig, *, save: bool = True) -> None:
        """Replace the config and (by default) persist it to disk."""
        with self._lock:
            self._config = config
            if save:
                config.save(self._path)


def now() -> float:
    """Wall-clock timestamp (wrapped so tests can monkeypatch it)."""
    return time.time()
