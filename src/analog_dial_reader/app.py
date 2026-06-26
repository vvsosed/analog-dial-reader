"""Live reading loop: camera -> detect -> map -> smooth -> overlay window."""

from __future__ import annotations

from pathlib import Path

import cv2

from . import overlay
from .camera import V4L2Camera
from .config import DEFAULT_CONFIG_PATH, CalibrationConfig
from .gauge import GaugeModel
from .pipeline import process_frame
from .smoothing import ReadingSmoother

_WINDOW = "analog-dial-reader (q to quit)"


def run(config_path: str | Path = DEFAULT_CONFIG_PATH) -> None:
    """Continuously read the gauge and display the value in an overlay window."""
    config = CalibrationConfig.load(config_path)
    gauge = GaugeModel.from_config(config)
    smoother = ReadingSmoother(config.smoothing_window)

    last_value: float | None = None

    with V4L2Camera(config.device_index) as cam:
        try:
            while True:
                frame = cam.read()
                last_value, outcome = process_frame(
                    frame, config, gauge, smoother, last_value
                )
                display = overlay.draw(
                    frame,
                    config,
                    angle=outcome.angle,
                    value=outcome.value,
                    stale=outcome.stale,
                )
                cv2.imshow(_WINDOW, display)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        finally:
            cv2.destroyAllWindows()
