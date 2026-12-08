"""Needle detection: find the needle's angle within a dial.

Strategy (classical CV, no training data):

1. Threshold the image to a binary needle mask, restricted to an annulus
   between ``inner_radius`` (excludes the central hub) and ``radius``. The
   threshold level is derived from the annulus pixels alone, so whatever
   surrounds the dial in the frame has no say in it.
2. Sweep rays outward from the center at every angle and sum the masked pixels
   along each ray. The ray with the strongest response points down the needle.
3. Refine that direction below the sweep's step with the centroid of the
   response around the strongest ray.

The radial sweep recovers the full 0-360 degree direction, unlike a Hough line
which is ambiguous modulo 180 degrees.

Angles are returned in degrees, math convention (0 = east, CCW positive).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


# How far either side of the strongest ray the needle's response is looked at
# when refining the angle. A needle is only a few degrees wide even at the hub.
_PEAK_HALF_WIDTH_DEG = 5.0


@dataclass
class NeedleReading:
    angle: float  # degrees, math convention
    confidence: float  # 0..1, fraction of the best ray covered by needle pixels


def _to_gray(frame: np.ndarray) -> np.ndarray:
    if frame.ndim == 3:
        return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return frame


def _annulus_mask(
    shape: tuple[int, int], center: tuple[int, int], inner_radius: int, radius: int
) -> np.ndarray:
    mask = np.zeros(shape[:2], np.uint8)
    thickness = -1 # fill the circle instead of outlining it
    white_fill = 255
    cv2.circle(mask, center, radius, white_fill, thickness)
    black_fill = 0
    cv2.circle(mask, center, inner_radius, black_fill, thickness)
    return mask


def _otsu_level(blur: np.ndarray, annulus: np.ndarray) -> float:
    """Otsu threshold level computed from the annulus pixels only.

    The rest of the frame (wall, bezel, glare) is not part of what we read, so
    it must not influence where needle and face are separated: a large bright
    or dark area outside the dial would otherwise drag the level away from it.
    """
    pixels = blur[annulus > 0]
    if pixels.size == 0:
        return 0.0
    level, _ = cv2.threshold(pixels, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return float(level)


def _binarize(blur: np.ndarray, level: float, invert: bool) -> np.ndarray:
    flag = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
    _, mask = cv2.threshold(blur, level, 255, flag)
    return mask


def _needle_mask(blur: np.ndarray, polarity: str, annulus: np.ndarray) -> np.ndarray:
    """Binary mask where needle pixels are 255, restricted to the annulus."""
    level = _otsu_level(blur, annulus)
    if polarity == "dark":
        chosen = _binarize(blur, level, invert=True)
    elif polarity == "light":
        chosen = _binarize(blur, level, invert=False)
    else:  # auto: the needle is the sparse foreground within the annulus
        dark = cv2.bitwise_and(_binarize(blur, level, invert=True), annulus)
        light = cv2.bitwise_and(_binarize(blur, level, invert=False), annulus)
        return dark if np.count_nonzero(dark) <= np.count_nonzero(light) else light
    return cv2.bitwise_and(chosen, annulus)


def _peak_offset(response: np.ndarray, best: int, angle_step: float) -> float:
    """Degrees from the strongest ray to the centre of the needle's response.

    The strongest ray alone resolves the direction only to ``angle_step``, and
    where neighbouring rays tie -- near the hub a needle is several rays wide --
    argmax returns the first of them, which skews the result to one side. The
    centroid of the response above half its peak height has neither problem.
    """
    half = max(1, round(_PEAK_HALF_WIDTH_DEG / angle_step))
    offsets = np.arange(-half, half + 1)
    # Modulo wraps the window across the 0/360 seam.
    window = response[(best + offsets) % len(response)].astype(np.float64)
    weights = np.clip(window - 0.5 * window[half], 0.0, None)
    total = weights.sum()
    if total == 0.0:
        return 0.0
    return float((weights * offsets).sum() / total) * angle_step


def _radial_argmax(
    mask: np.ndarray,
    center: tuple[int, int],
    inner_radius: int,
    radius: int,
    angle_step: float,
) -> tuple[float, float]:
    """Return (angle_deg, coverage) of the needle found by a radial sweep.

    Sweeps a ray outward from the center at every angle and sums the needle
    pixels along it; the angle with the most pixels is the needle direction,
    refined to a fraction of ``angle_step`` by :func:`_peak_offset`.
    """
    cx, cy = center
    height, width = mask.shape[:2]

    # The two axes we sweep over: every candidate angle, and every radius step
    # from the hub edge out to the rim (the annulus we sample along).
    angles_deg = np.arange(0.0, 360.0, angle_step)  # (A,) directions to test
    angles = np.deg2rad(angles_deg)
    radii = np.arange(inner_radius, radius, dtype=np.float64)  # (R,) distances

    # Shape angles as a column (A, 1) and radii as a row (1, R) so they
    # broadcast to an (A, R) grid covering every (angle, radius) pair at once.
    cos = np.cos(angles)[:, None]  # (A, 1)
    sin = np.sin(angles)[:, None]  # (A, 1)
    rr = radii[None, :]  # (1, R)

    # Pixel coordinates of each sample point. Image y grows downward while the
    # math angle is CCW positive, so subtract for y (keeps "up" = +90 deg).
    # Round to the nearest pixel: truncating would shift every sample half a
    # pixel towards the top-left and tilt the result with it.
    # clip stops rays that reach the frame edge from indexing out of bounds.
    xs = np.clip(np.rint(cx + rr * cos).astype(np.intp), 0, width - 1)  # (A, R)
    ys = np.clip(np.rint(cy - rr * sin).astype(np.intp), 0, height - 1)  # (A, R)

    # Read the mask at every sample, then total each ray. A ray running down
    # the needle hits mostly 255s; a ray over empty dial sums to ~0.
    samples = mask[ys, xs]  # (A, R), values 0 or 255
    response = samples.sum(axis=1)  # (A,) total needle coverage per angle
    best = int(np.argmax(response))  # strongest ray = needle direction

    # Confidence: fraction of the winning ray covered by needle pixels, where
    # len(radii) * 255 is the max possible (every sample a needle pixel).
    coverage = float(response[best]) / (len(radii) * 255.0) if len(radii) else 0.0
    angle = (angles_deg[best] + _peak_offset(response, best, angle_step)) % 360.0
    return float(angle), coverage


def detect_needle_angle(
    frame: np.ndarray,
    center: tuple[int, int],
    radius: int,
    inner_radius: int,
    polarity: str = "auto",
    angle_step: float = 1.0,
    min_confidence: float = 0.25,
) -> NeedleReading | None:
    """Detect the needle angle in ``frame``.

    Returns a ``NeedleReading`` or ``None`` if no confident needle is found.
    """
    gray = _to_gray(frame)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    annulus = _annulus_mask(gray.shape, center, inner_radius, radius)
    mask = _needle_mask(blur, polarity, annulus)

    angle, coverage = _radial_argmax(mask, center, inner_radius, radius, angle_step)
    if coverage < min_confidence:
        return None
    return NeedleReading(angle=angle, confidence=coverage)
