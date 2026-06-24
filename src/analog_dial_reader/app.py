"""Live reading loop: camera -> detect -> map -> smooth -> overlay window."""

from __future__ import annotations

from pathlib import Path

import cv2

from . import overlay
from .camera import V4L2Camera
from .config import DEFAULT_CONFIG_PATH, CalibrationConfig
from .detector import detect_needle_angle
from .gauge import GaugeModel
from .smoothing import ReadingSmoother

_WINDOW = "analog-dial-reader (q to quit)"


def run(config_path: str | Path = DEFAULT_CONFIG_PATH) -> None:
    """Continuously read the gauge and display the value in an overlay window."""
    config = CalibrationConfig.load(config_path)
    gauge = GaugeModel.from_config(config)
    smoother = ReadingSmoother(config.smoothing_window)
    center = (int(config.center[0]), int(config.center[1]))

    last_value: float | None = None

    with V4L2Camera(config.device_index) as cam:
        try:
            while True:
                frame = cam.read()
                reading = detect_needle_angle(
                    frame,
                    center=center,
                    radius=config.radius,
                    inner_radius=config.inner_radius,
                    polarity=config.needle_polarity,
                )

                if reading is not None:
                    last_value = smoother.update(gauge.value(reading.angle))
                    angle = reading.angle
                    stale = False
                else:
                    angle = None
                    stale = True

                display = overlay.draw(
                    frame, config, angle=angle, value=last_value, stale=stale
                )
                cv2.imshow(_WINDOW, display)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        finally:
            cv2.destroyAllWindows()
