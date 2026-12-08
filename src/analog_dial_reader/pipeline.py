"""Pure, GUI-free core of the reading and calibration flows.

These functions hold the logic that used to live inside the cv2/stdin loops in
``app.py`` and ``calibrate.py``, so the desktop tools and the headless server can
share it. No camera, no windows, no stdin -- just frames in, data out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .config import CalibrationConfig, NeedlePolarity
from .detector import detect_needle_angle
from .gauge import GaugeModel
from .geometry import point_to_angle
from .smoothing import ReadingSmoother


@dataclass(frozen=True)
class FrameOutcome:
    """What one processed frame yields, ready for overlay or serialisation."""

    angle: float | None
    value: float | None
    confidence: float | None
    stale: bool


def process_frame(
    frame: np.ndarray,
    config: CalibrationConfig,
    gauge: GaugeModel,
    smoother: ReadingSmoother,
    last_value: float | None,
) -> tuple[float | None, FrameOutcome]:
    """Detect the needle in one frame and map it to a smoothed gauge value.

    Returns ``(new_last_value, outcome)``. On a confident detection the value is
    pushed through the smoother and ``stale`` is False; otherwise ``last_value``
    is carried forward unchanged and ``stale`` is True.
    """
    reading = detect_needle_angle(
        frame,
        center=(int(config.center[0]), int(config.center[1])),
        radius=config.radius,
        inner_radius=config.inner_radius,
        polarity=config.needle_polarity,
    )
    if reading is not None:
        value = smoother.update(gauge.value(reading.angle))
        return value, FrameOutcome(
            angle=reading.angle,
            value=value,
            confidence=reading.confidence,
            stale=False,
        )
    return last_value, FrameOutcome(
        angle=None, value=last_value, confidence=None, stale=True
    )


def default_inner_radius(radius: int) -> int:
    """Hub-exclusion radius heuristic: a small fraction of the outer radius."""
    return max(8, int(radius * 0.12))


def config_from_points(
    *,
    center: tuple[int, int],
    min_tick: tuple[int, int],
    max_tick: tuple[int, int],
    min_value: float,
    max_value: float,
    inner_radius: int | None = None,
    sweep_clockwise: bool = True,
    device_index: int = 2,
    needle_polarity: NeedlePolarity = "auto",
    smoothing_window: int = 5,
) -> CalibrationConfig:
    """Build a ``CalibrationConfig`` from three clicked points plus form params.

    ``radius`` is the larger of the center->min and center->max distances; the
    tick angles come from ``point_to_angle``. When ``inner_radius`` is None it
    falls back to :func:`default_inner_radius`. Raises ``ConfigError`` when the
    points do not describe a readable gauge (e.g. they coincide).
    """
    center = (int(center[0]), int(center[1]))
    radius = int(max(math.dist(center, min_tick), math.dist(center, max_tick)))
    if inner_radius is None:
        inner_radius = default_inner_radius(radius)
    return CalibrationConfig(
        center=center,
        radius=radius,
        inner_radius=int(inner_radius),
        min_angle=point_to_angle(center, min_tick),
        max_angle=point_to_angle(center, max_tick),
        min_value=min_value,
        max_value=max_value,
        sweep_clockwise=sweep_clockwise,
        device_index=device_index,
        needle_polarity=needle_polarity,
        smoothing_window=smoothing_window,
    )
