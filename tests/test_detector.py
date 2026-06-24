"""Tests for needle detection against synthetic gauge images."""

import numpy as np
import pytest

from analog_dial_reader.detector import detect_needle_angle

from .synthetic import angular_diff, synthetic_gauge

CENTER = (200, 200)
RADIUS = 180
INNER = 20
TOLERANCE_DEG = 3.0

ANGLES = [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0, -45.0]


@pytest.mark.parametrize("angle", ANGLES)
def test_recovers_known_angle_dark_needle(angle):
    img = synthetic_gauge(angle, center=CENTER, polarity="dark")
    reading = detect_needle_angle(
        img, center=CENTER, radius=RADIUS, inner_radius=INNER, polarity="dark"
    )
    assert reading is not None
    assert angular_diff(reading.angle, angle) <= TOLERANCE_DEG


@pytest.mark.parametrize("angle", ANGLES)
def test_recovers_known_angle_light_needle(angle):
    img = synthetic_gauge(angle, center=CENTER, polarity="light")
    reading = detect_needle_angle(
        img, center=CENTER, radius=RADIUS, inner_radius=INNER, polarity="light"
    )
    assert reading is not None
    assert angular_diff(reading.angle, angle) <= TOLERANCE_DEG


@pytest.mark.parametrize("polarity", ["dark", "light"])
def test_auto_polarity_recovers_angle(polarity):
    angle = 120.0
    img = synthetic_gauge(angle, center=CENTER, polarity=polarity)
    reading = detect_needle_angle(
        img, center=CENTER, radius=RADIUS, inner_radius=INNER, polarity="auto"
    )
    assert reading is not None
    assert angular_diff(reading.angle, angle) <= TOLERANCE_DEG


def test_confidence_is_high_for_clear_needle():
    img = synthetic_gauge(90.0, center=CENTER, polarity="dark")
    reading = detect_needle_angle(
        img, center=CENTER, radius=RADIUS, inner_radius=INNER, polarity="dark"
    )
    assert reading is not None
    assert reading.confidence > 0.5


def test_blank_face_returns_none():
    img = np.full((400, 400, 3), 230, np.uint8)  # uniform, no needle
    reading = detect_needle_angle(
        img, center=CENTER, radius=RADIUS, inner_radius=INNER, polarity="dark"
    )
    assert reading is None
