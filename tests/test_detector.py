"""Tests for needle detection against synthetic gauge images."""

import cv2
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


@pytest.mark.parametrize("polarity", ["dark", "auto"])
def test_bright_surroundings_do_not_skew_the_threshold(polarity):
    # A mid-grey face with a dark needle, in a frame that is mostly far brighter
    # than the dial. Everything outside the annulus must be irrelevant to which
    # pixels count as needle.
    center = (320, 240)
    img = np.full((480, 640, 3), 250, np.uint8)  # bright surroundings
    cv2.circle(img, center, 110, (110, 110, 110), -1)  # mid-grey dial face
    cv2.line(img, center, (320, 150), (30, 30, 30), 4)  # needle straight up

    reading = detect_needle_angle(
        img, center=center, radius=100, inner_radius=12, polarity=polarity
    )

    assert reading is not None
    assert angular_diff(reading.angle, 90.0) <= TOLERANCE_DEG
