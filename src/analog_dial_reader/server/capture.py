"""The capture thread: sole owner of the camera and the detection loop.

A single daemon thread reads frames, runs the (blocking) detector, encodes the
results to JPEG, and publishes them to a :class:`GaugeState`. HTTP handlers only
ever read that shared state -- they never touch the camera, which keeps the
single-consumer ``cv2.VideoCapture`` race-free.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

import cv2

from .. import overlay
from ..camera import CameraError, V4L2Camera
from ..config import CalibrationConfig
from ..gauge import GaugeModel
from ..pipeline import process_frame
from ..smoothing import ReadingSmoother
from .state import ConfigStore, GaugeState, Reading, now

_DEFAULT_DEVICE = 2
_RETRY_SECONDS = 1.0
_JPEG_PARAMS = [cv2.IMWRITE_JPEG_QUALITY, 80]


class CaptureWorker:
    """Owns the camera + detection loop on its own daemon thread."""

    def __init__(
        self,
        state: GaugeState,
        config_store: ConfigStore,
        *,
        device_override: int | None = None,
        camera_factory: Callable[[int], V4L2Camera] = V4L2Camera,
    ) -> None:
        self._state = state
        self._store = config_store
        self._device_override = device_override
        # Injectable so the loop can be tested against a fake camera.
        self._camera_factory = camera_factory
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._reload = threading.Event()
        self._camera_open = False
        self._fps = 0.0

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="gauge-capture", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
        self._thread = None

    def reload_config(self) -> None:
        """Signal the loop to re-read the config (and reopen the camera if the
        device changed). Safe to call from an HTTP handler thread."""
        self._reload.set()

    # -- status (for /api/health) -----------------------------------------

    @property
    def camera_open(self) -> bool:
        return self._camera_open

    @property
    def fps(self) -> float:
        return self._fps

    # -- internals ---------------------------------------------------------

    def _device_index(self, config: CalibrationConfig | None) -> int:
        if self._device_override is not None:
            return self._device_override
        if config is not None:
            return config.device_index
        return _DEFAULT_DEVICE

    def _build_model(
        self, config: CalibrationConfig | None
    ) -> tuple[GaugeModel | None, ReadingSmoother | None]:
        if config is None:
            return None, None
        return GaugeModel.from_config(config), ReadingSmoother(config.smoothing_window)

    def _loop(self) -> None:
        cam: V4L2Camera | None = None
        device = -1
        config = self._store.get()
        gauge, smoother = self._build_model(config)
        last_value: float | None = None
        seq = 0
        last_tick = now()

        try:
            while not self._stop.is_set():
                if self._reload.is_set():
                    self._reload.clear()
                    config = self._store.get()
                    gauge, smoother = self._build_model(config)
                    last_value = None  # fresh smoother; drop carried-over value

                wanted_device = self._device_index(config)
                if cam is None or wanted_device != device:
                    cam = self._reopen(cam, wanted_device)
                    device = wanted_device
                    if cam is None:
                        self._stop.wait(_RETRY_SECONDS)
                        continue

                try:
                    frame = cam.read()
                except CameraError:
                    self._camera_lost()
                    cam.release()
                    cam = None
                    self._stop.wait(_RETRY_SECONDS)
                    continue

                seq += 1
                if config is not None and gauge is not None and smoother is not None:
                    last_value, outcome = process_frame(
                        frame, config, gauge, smoother, last_value
                    )
                    angle, value, confidence, stale = (
                        outcome.angle,
                        outcome.value,
                        outcome.confidence,
                        outcome.stale,
                    )
                else:
                    angle = value = confidence = None
                    stale = True

                jpeg = _encode(frame)
                overlay_jpeg = None
                if self._state.overlay_wanted():
                    if config is None:
                        # Nothing to draw before the first calibration, but
                        # whoever watches the overlay stream (the Live tab)
                        # still needs to see the camera.
                        overlay_jpeg = jpeg
                    else:
                        drawn = overlay.draw(
                            frame, config, angle=angle, value=value, stale=stale
                        )
                        overlay_jpeg = _encode(drawn)

                reading = Reading(
                    value=value,
                    angle=angle,
                    confidence=confidence,
                    stale=stale,
                    timestamp=now(),
                    frame_seq=seq,
                )
                self._state.publish(
                    reading=reading,
                    jpeg=jpeg,
                    overlay_jpeg=overlay_jpeg,
                    shape=(frame.shape[0], frame.shape[1]),
                )

                tick = now()
                dt = tick - last_tick
                if dt > 0:
                    self._fps = 0.9 * self._fps + 0.1 * (1.0 / dt) if self._fps else 1.0 / dt
                last_tick = tick
        finally:
            if cam is not None:
                cam.release()
            self._camera_open = False

    def _reopen(self, cam: V4L2Camera | None, device: int) -> V4L2Camera | None:
        if cam is not None:
            cam.release()
        try:
            new_cam = self._camera_factory(device).open()
        except CameraError:
            self._camera_lost()
            return None
        self._camera_open = True
        return new_cam

    def _camera_lost(self) -> None:
        """No frames are arriving: say so, rather than leaving the last reading
        looking live to ``/api/reading`` and the MQTT publisher."""
        self._camera_open = False
        self._fps = 0.0
        self._state.mark_stale()


def _encode(frame) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, _JPEG_PARAMS)
    if not ok:
        return b""
    return buf.tobytes()
