"""Helpers for generating synthetic gauge images in tests."""

from __future__ import annotations

import cv2
import numpy as np


def synthetic_gauge(
    angle_deg: float,
    size: int = 400,
    center: tuple[int, int] = (200, 200),
    length: int = 150,
    polarity: str = "dark",
    thickness: int = 4,
) -> np.ndarray:
    """Draw a gauge face with a single needle pointing at ``angle_deg``.

    Angle is in math convention (0 = east, counter-clockwise positive). With a
    ``dark`` polarity the needle is dark on a light face; ``light`` is the
    inverse. Returns a BGR uint8 image.
    """
    if polarity == "dark":
        img = np.full((size, size, 3), 230, np.uint8)  # light face
        color = (20, 20, 20)  # dark needle
    else:
        img = np.full((size, size, 3), 30, np.uint8)  # dark face
        color = (240, 240, 240)  # light needle

    cx, cy = center
    rad = np.deg2rad(angle_deg)
    tip = (int(round(cx + length * np.cos(rad))), int(round(cy - length * np.sin(rad))))
    cv2.line(img, center, tip, color, thickness)
    cv2.circle(img, center, 8, color, -1)  # central hub
    return img


def angular_diff(a: float, b: float) -> float:
    """Smallest absolute difference between two angles in degrees (0..180)."""
    return abs((a - b + 180.0) % 360.0 - 180.0)
