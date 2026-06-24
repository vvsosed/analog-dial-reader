"""Tests for the GaugeModel angle->value mapping.

Angles are in degrees, math convention (0 = east, counter-clockwise positive).

The reference gauge is a typical 270-degree pressure gauge whose needle sweeps
*clockwise* over the top: min tick at 225 deg (south-west), max tick at -45 deg
(south-east), passing through 90 deg (north). The bottom 90 deg is the dead zone.
"""

import pytest

from analog_dial_reader.config import CalibrationConfig
from analog_dial_reader.gauge import GaugeModel


def cw_gauge() -> GaugeModel:
    return GaugeModel(
        min_angle=225.0,
        max_angle=-45.0,
        min_value=0.0,
        max_value=10.0,
        sweep_clockwise=True,
    )


def ccw_gauge() -> GaugeModel:
    return GaugeModel(
        min_angle=-45.0,
        max_angle=225.0,
        min_value=0.0,
        max_value=10.0,
        sweep_clockwise=False,
    )


def test_min_angle_maps_to_min_value():
    assert cw_gauge().value(225.0) == pytest.approx(0.0)


def test_max_angle_maps_to_max_value():
    assert cw_gauge().value(-45.0) == pytest.approx(10.0)


def test_equivalent_wrapped_angle_maps_same():
    # -45 deg and 315 deg are the same direction.
    assert cw_gauge().value(315.0) == pytest.approx(10.0)


def test_midpoint_angle_maps_to_mid_value():
    # 90 deg (north) is the centre of the swept arc.
    assert cw_gauge().value(90.0) == pytest.approx(5.0)


def test_linear_interpolation():
    # 180 deg is 45 deg of clockwise travel out of 270 -> 1/6 of range.
    assert cw_gauge().value(180.0) == pytest.approx(10.0 / 6.0)


def test_dead_zone_near_max_clamps_to_max():
    # 290 deg sits in the bottom dead zone, closer to the max (315) end.
    assert cw_gauge().value(290.0) == pytest.approx(10.0)


def test_dead_zone_near_min_clamps_to_min():
    # 250 deg sits in the bottom dead zone, closer to the min (225) end.
    assert cw_gauge().value(250.0) == pytest.approx(0.0)


def test_counter_clockwise_endpoints_and_mid():
    g = ccw_gauge()
    assert g.value(-45.0) == pytest.approx(0.0)
    assert g.value(225.0) == pytest.approx(10.0)
    assert g.value(90.0) == pytest.approx(5.0)


def test_from_config():
    config = CalibrationConfig(
        center=(100, 100),
        radius=80,
        inner_radius=10,
        min_angle=225.0,
        max_angle=-45.0,
        min_value=0.0,
        max_value=10.0,
        sweep_clockwise=True,
    )
    g = GaugeModel.from_config(config)
    assert g.value(90.0) == pytest.approx(5.0)
