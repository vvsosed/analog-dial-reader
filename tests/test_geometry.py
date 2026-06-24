"""Tests for point<->angle geometry helpers."""

import pytest

from analog_dial_reader.geometry import angle_to_point, point_to_angle

CENTER = (100, 100)


def test_point_to_angle_east_is_zero():
    assert point_to_angle(CENTER, (200, 100)) == pytest.approx(0.0)


def test_point_to_angle_north_is_ninety():
    # Smaller y is "up" in image coordinates -> 90 degrees math convention.
    assert point_to_angle(CENTER, (100, 0)) == pytest.approx(90.0)


def test_point_to_angle_west_is_oneeighty():
    assert abs(point_to_angle(CENTER, (0, 100))) == pytest.approx(180.0)


def test_point_to_angle_south_is_minus_ninety():
    assert point_to_angle(CENTER, (100, 200)) == pytest.approx(-90.0)


def test_angle_to_point_east():
    assert angle_to_point(CENTER, 50, 0.0) == (150, 100)


def test_angle_to_point_north():
    assert angle_to_point(CENTER, 50, 90.0) == (100, 50)


@pytest.mark.parametrize("angle", [0.0, 30.0, 90.0, 150.0, 200.0, 315.0])
def test_round_trip(angle):
    point = angle_to_point(CENTER, 60, angle)
    recovered = point_to_angle(CENTER, point) % 360.0
    assert recovered == pytest.approx(angle % 360.0, abs=1.0)
