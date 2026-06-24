"""Draw the calibration geometry and the current reading onto a frame."""

from __future__ import annotations

import cv2
import numpy as np

from .config import CalibrationConfig
from .geometry import angle_to_point

# BGR colours.
_ROI = (0, 200, 0)
_CENTER = (0, 0, 255)
_MIN_TICK = (255, 128, 0)
_MAX_TICK = (0, 128, 255)
_NEEDLE = (0, 255, 255)
_TEXT = (0, 255, 255)


def draw(
    frame: np.ndarray,
    config: CalibrationConfig,
    angle: float | None = None,
    value: float | None = None,
    stale: bool = False,
) -> np.ndarray:
    """Return a copy of ``frame`` annotated with ROI, ticks, needle and value."""
    out = frame.copy()
    center = (int(config.center[0]), int(config.center[1]))

    cv2.circle(out, center, config.radius, _ROI, 1)
    cv2.circle(out, center, config.inner_radius, _ROI, 1)
    cv2.circle(out, center, 3, _CENTER, -1)

    cv2.line(out, center, angle_to_point(center, config.radius, config.min_angle), _MIN_TICK, 2)
    cv2.line(out, center, angle_to_point(center, config.radius, config.max_angle), _MAX_TICK, 2)

    if angle is not None:
        cv2.line(out, center, angle_to_point(center, config.radius, angle), _NEEDLE, 2)

    if value is not None:
        label = f"{value:.2f}"
        if stale:
            label += " (stale)"
        cv2.putText(out, label, (10, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, _TEXT, 2)

    return out
