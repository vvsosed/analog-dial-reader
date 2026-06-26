"""Live reading loop: camera -> detect -> map -> smooth -> print to terminal.

Text-mode only, no OpenCV window. A line is printed whenever the reading
changes -- either the value (to 2 decimals) or the live/stale state -- so a
steady needle stays quiet. Runs until interrupted with Ctrl-C.
"""

from __future__ import annotations

from pathlib import Path

from .camera import V4L2Camera
from .config import DEFAULT_CONFIG_PATH, CalibrationConfig
from .gauge import GaugeModel
from .pipeline import FrameOutcome, process_frame
from .smoothing import ReadingSmoother


def _format(outcome: FrameOutcome) -> str:
    """Render one processed frame as a human-readable status line."""
    if outcome.value is None:
        return "no reading"
    parts = [f"value={outcome.value:.2f}"]
    if outcome.angle is not None:
        parts.append(f"angle={outcome.angle:.1f}°")
    if outcome.confidence is not None:
        parts.append(f"conf={outcome.confidence:.2f}")
    parts.append("STALE" if outcome.stale else "live")
    return "  ".join(parts)


def _change_key(outcome: FrameOutcome) -> tuple[float | None, bool]:
    """The signal we watch to decide whether a new line is worth printing.

    Angle and confidence drift every frame, so they can't gate output; the
    rounded value and the stale flag are what make a reading meaningfully new.
    """
    value = None if outcome.value is None else round(outcome.value, 2)
    return value, outcome.stale


def run(config_path: str | Path = DEFAULT_CONFIG_PATH) -> None:
    """Continuously read the gauge and print the value to the terminal.

    Prints a line only when the reading changes; loops until Ctrl-C.
    """
    config = CalibrationConfig.load(config_path)
    gauge = GaugeModel.from_config(config)
    smoother = ReadingSmoother(config.smoothing_window)

    last_value: float | None = None
    last_key: tuple[float | None, bool] | None = None

    print(f"reading device {config.device_index} — Ctrl-C to quit", flush=True)
    with V4L2Camera(config.device_index) as cam:
        try:
            while True:
                frame = cam.read()
                last_value, outcome = process_frame(
                    frame, config, gauge, smoother, last_value
                )
                key = _change_key(outcome)
                if key != last_key:
                    print(_format(outcome), flush=True)
                    last_key = key
        except KeyboardInterrupt:
            print(flush=True)
