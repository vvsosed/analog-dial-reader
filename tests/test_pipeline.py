"""Tests for the pure pipeline core shared by the desktop tools and the server."""

import math

import numpy as np
import pytest

from analog_dial_reader.config import CalibrationConfig, ConfigError
from analog_dial_reader.gauge import GaugeModel
from analog_dial_reader.geometry import point_to_angle
from analog_dial_reader.pipeline import (
    FrameOutcome,
    config_from_points,
    default_inner_radius,
    process_frame,
)
from analog_dial_reader.smoothing import ReadingSmoother

from .synthetic import angular_diff, synthetic_gauge


# --- config_from_points ---------------------------------------------------


def test_radius_is_max_of_the_two_tick_distances():
    config = config_from_points(
        center=(200, 200),
        min_tick=(200, 300),  # 100px away
        max_tick=(360, 200),  # 160px away
        min_value=0.0,
        max_value=10.0,
    )
    assert config.radius == 160


def test_angles_match_point_to_angle():
    center = (200, 200)
    min_tick = (120, 280)
    max_tick = (300, 120)
    config = config_from_points(
        center=center,
        min_tick=min_tick,
        max_tick=max_tick,
        min_value=0.0,
        max_value=10.0,
    )
    assert config.min_angle == pytest.approx(point_to_angle(center, min_tick))
    assert config.max_angle == pytest.approx(point_to_angle(center, max_tick))


def test_inner_radius_defaults_to_heuristic_when_none():
    config = config_from_points(
        center=(200, 200),
        min_tick=(200, 320),  # radius 120 -> 12% = 14
        max_tick=(200, 80),
        min_value=0.0,
        max_value=10.0,
    )
    assert config.inner_radius == default_inner_radius(config.radius)
    assert config.inner_radius == 14


def test_inner_radius_explicit_is_kept():
    config = config_from_points(
        center=(200, 200),
        min_tick=(200, 320),
        max_tick=(200, 80),
        min_value=0.0,
        max_value=10.0,
        inner_radius=33,
    )
    assert config.inner_radius == 33


def test_coincident_points_are_rejected():
    # All three clicks on one pixel: no radius, no angles -- not a gauge.
    with pytest.raises(ConfigError):
        config_from_points(
            center=(200, 200),
            min_tick=(200, 200),
            max_tick=(200, 200),
            min_value=0.0,
            max_value=10.0,
        )


def test_default_inner_radius_floor():
    assert default_inner_radius(10) == 8  # 12% would be 1, floored to 8


def test_form_params_pass_through():
    config = config_from_points(
        center=(200, 200),
        min_tick=(200, 300),
        max_tick=(300, 200),
        min_value=1.5,
        max_value=9.5,
        sweep_clockwise=False,
        device_index=4,
        needle_polarity="light",
        smoothing_window=9,
    )
    assert config.min_value == 1.5
    assert config.max_value == 9.5
    assert config.sweep_clockwise is False
    assert config.device_index == 4
    assert config.needle_polarity == "light"
    assert config.smoothing_window == 9


# --- process_frame --------------------------------------------------------


def _config_for_synthetic() -> CalibrationConfig:
    """A config whose geometry matches tests.synthetic.synthetic_gauge."""
    return config_from_points(
        center=(200, 200),
        min_tick=(200, 50),   # 90 deg, value 0
        max_tick=(350, 200),  # 0 deg, value 100
        min_value=0.0,
        max_value=100.0,
        sweep_clockwise=True,
    )


def test_process_frame_detects_and_maps():
    config = _config_for_synthetic()
    gauge = GaugeModel.from_config(config)
    smoother = ReadingSmoother(config.smoothing_window)

    frame = synthetic_gauge(45.0)  # halfway between 90deg (min) and 0deg (max)
    value, outcome = process_frame(frame, config, gauge, smoother, None)

    assert outcome.stale is False
    assert outcome.angle is not None
    assert angular_diff(outcome.angle, 45.0) < 5.0
    assert outcome.value == value
    assert value == pytest.approx(50.0, abs=5.0)
    assert outcome.confidence is not None and outcome.confidence > 0.0


def test_process_frame_blank_is_stale_and_carries_last_value():
    config = _config_for_synthetic()
    gauge = GaugeModel.from_config(config)
    smoother = ReadingSmoother(config.smoothing_window)

    blank = np.full((400, 400, 3), 230, np.uint8)  # uniform light face, no needle
    value, outcome = process_frame(blank, config, gauge, smoother, 42.0)

    assert outcome.stale is True
    assert outcome.angle is None
    assert outcome.confidence is None
    assert value == 42.0  # carried forward unchanged
    assert outcome.value == 42.0
    assert isinstance(outcome, FrameOutcome)
