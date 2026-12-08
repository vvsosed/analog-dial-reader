"""Interactive calibration tool.

The user clicks three points on a live frame -- the dial center, the min tick,
and the max tick -- then answers a few prompts. The result is written to a
``CalibrationConfig`` JSON file for the live reader to reuse.
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2

from . import overlay
from .camera import V4L2Camera
from .config import (
    DEFAULT_CONFIG_PATH,
    NEEDLE_POLARITIES,
    CalibrationConfig,
    ConfigError,
)
from .detector import detect_needle_angle
from .geometry import point_to_angle
from .pipeline import config_from_points, default_inner_radius

_WINDOW = "calibrate - click: center, min tick, max tick (r=reset, q=quit)"
_CLICK_LABELS = ["center", "min tick", "max tick"]


def _on_mouse(event: int, x: int, y: int, flags: int, clicks: list) -> None:
    if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < 3:
        clicks.append((x, y))


def _collect_clicks(cam: V4L2Camera) -> list[tuple[int, int]] | None:
    """Show the live feed and collect the three calibration clicks."""
    clicks: list[tuple[int, int]] = []
    cv2.namedWindow(_WINDOW)
    cv2.setMouseCallback(_WINDOW, _on_mouse, clicks)
    try:
        while True:
            frame = cam.read()
            for i, point in enumerate(clicks):
                cv2.circle(frame, point, 5, (0, 0, 255), -1)
                cv2.putText(frame, _CLICK_LABELS[i], (point[0] + 8, point[1]),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
            if len(clicks) < 3:
                cv2.putText(frame, f"click the {_CLICK_LABELS[len(clicks)]}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.imshow(_WINDOW, frame)
            key = cv2.waitKey(30) & 0xFF
            if key == ord("q"):
                return None
            if key == ord("r"):
                clicks.clear()
            if len(clicks) == 3:
                cv2.imshow(_WINDOW, frame)
                cv2.waitKey(400)
                return clicks
    finally:
        cv2.destroyWindow(_WINDOW)


def _ask_float(prompt: str) -> float:
    while True:
        try:
            return float(input(prompt))
        except ValueError:
            print("  please enter a number")


def _ask_int(prompt: str, default: int) -> int:
    raw = input(f"{prompt} [{default}]: ").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _ask_polarity() -> str:
    while True:
        answer = input("needle polarity dark/light/auto [auto]: ").strip().lower()
        if not answer:
            return "auto"
        if answer in NEEDLE_POLARITIES:
            return answer
        print("  please enter dark, light or auto")


def run_calibration(
    config_path: str | Path = DEFAULT_CONFIG_PATH, device_index: int = 2
) -> CalibrationConfig | None:
    """Run interactive calibration and save the resulting config.

    Returns the saved config, or ``None`` if the user aborted.
    """
    with V4L2Camera(device_index) as cam:
        clicks = _collect_clicks(cam)

    if clicks is None:
        print("calibration aborted")
        return None

    center, min_pt, max_pt = clicks
    radius = int(max(math.dist(center, min_pt), math.dist(center, max_pt)))

    print(f"\ncenter={center}  radius={radius}px")
    print(
        f"min tick angle={point_to_angle(center, min_pt):.1f}deg  "
        f"max tick angle={point_to_angle(center, max_pt):.1f}deg\n"
    )

    min_value = _ask_float("min value (at min tick): ")
    max_value = _ask_float("max value (at max tick): ")
    inner_radius = _ask_int("inner radius (hub exclusion)", default_inner_radius(radius))
    sweep_clockwise = input("needle sweeps clockwise from min to max? [Y/n]: ").strip().lower() != "n"
    polarity = _ask_polarity()

    try:
        config = config_from_points(
            center=center,
            min_tick=min_pt,
            max_tick=max_pt,
            min_value=min_value,
            max_value=max_value,
            inner_radius=inner_radius,
            sweep_clockwise=sweep_clockwise,
            device_index=device_index,
            needle_polarity=polarity,
        )
    except ConfigError as exc:
        print(f"\ncalibration rejected, nothing saved: {exc}")
        return None
    config.save(config_path)
    print(f"\nsaved calibration to {config_path}")

    _preview(config)
    return config


def _preview(config: CalibrationConfig) -> None:
    """Show a live overlay so the user can confirm the calibration."""
    print("showing preview - press q to finish")
    window = "calibration preview (q to close)"
    with V4L2Camera(config.device_index) as cam:
        try:
            while True:
                frame = cam.read()
                reading = detect_needle_angle(
                    frame,
                    center=(int(config.center[0]), int(config.center[1])),
                    radius=config.radius,
                    inner_radius=config.inner_radius,
                    polarity=config.needle_polarity,
                )
                angle = reading.angle if reading else None
                cv2.imshow(window, overlay.draw(frame, config, angle=angle))
                if cv2.waitKey(30) & 0xFF == ord("q"):
                    break
        finally:
            cv2.destroyWindow(window)
