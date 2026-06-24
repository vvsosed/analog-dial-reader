"""Geometry helpers shared by calibration and overlay drawing.

Angles are in degrees, math convention (0 = east, counter-clockwise positive).
Because image y grows downward, the vertical component is negated so that a
point above the center reads as +90 degrees.
"""

from __future__ import annotations

import math


def point_to_angle(center: tuple[int, int], point: tuple[int, int]) -> float:
    """Angle, in degrees, of ``point`` relative to ``center``."""
    cx, cy = center
    px, py = point
    return math.degrees(math.atan2(-(py - cy), px - cx))


def angle_to_point(
    center: tuple[int, int], radius: float, angle_deg: float
) -> tuple[int, int]:
    """Pixel at ``radius`` from ``center`` in the direction ``angle_deg``."""
    cx, cy = center
    rad = math.radians(angle_deg)
    x = cx + radius * math.cos(rad)
    y = cy - radius * math.sin(rad)
    return int(round(x)), int(round(y))
