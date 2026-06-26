"""Tests for the API wire models and their conversion to/from dataclasses."""

import pytest
from pydantic import ValidationError

from analog_dial_reader.config import CalibrationConfig
from analog_dial_reader.server.schemas import (
    CalibratePointsRequest,
    ConfigSchema,
    ConfigUpdate,
    ReadingSchema,
)
from analog_dial_reader.server.state import Reading


def _config() -> CalibrationConfig:
    return CalibrationConfig(
        center=(320, 240),
        radius=160,
        inner_radius=20,
        min_angle=225.0,
        max_angle=-45.0,
        min_value=0.0,
        max_value=10.0,
        sweep_clockwise=True,
        device_index=2,
        needle_polarity="auto",
        smoothing_window=5,
    )


def test_config_schema_round_trips_dataclass():
    config = _config()
    restored = ConfigSchema.from_config(config).to_config()
    assert restored == config


def test_config_schema_center_serialises_as_list():
    dumped = ConfigSchema.from_config(_config()).model_dump()
    assert dumped["center"] == (320, 240)
    # JSON mode turns the tuple into a list for the wire.
    assert ConfigSchema.from_config(_config()).model_dump(mode="json")["center"] == [320, 240]


def test_bad_polarity_is_rejected():
    with pytest.raises(ValidationError):
        ConfigSchema(
            center=(1, 2), radius=10, inner_radius=2, min_angle=0, max_angle=1,
            min_value=0, max_value=1, sweep_clockwise=True, needle_polarity="purple",
        )


def test_non_positive_radius_is_rejected():
    with pytest.raises(ValidationError):
        ConfigSchema(
            center=(1, 2), radius=0, inner_radius=2, min_angle=0, max_angle=1,
            min_value=0, max_value=1, sweep_clockwise=True,
        )


def test_config_update_overlays_only_supplied_fields():
    base = _config()
    updated = ConfigUpdate(min_value=1.0, sweep_clockwise=False).apply_to(base)
    assert updated.min_value == 1.0
    assert updated.sweep_clockwise is False
    # Untouched fields are preserved.
    assert updated.center == base.center
    assert updated.max_value == base.max_value


def test_config_update_center_becomes_tuple():
    updated = ConfigUpdate(center=(5, 6)).apply_to(_config())
    assert updated.center == (5, 6)
    assert isinstance(updated.center, tuple)


def test_calibrate_request_defaults():
    req = CalibratePointsRequest(
        center=(100, 100), min_tick=(100, 200), max_tick=(200, 100),
        min_value=0.0, max_value=10.0,
    )
    assert req.inner_radius is None
    assert req.sweep_clockwise is True
    assert req.needle_polarity == "auto"


def test_reading_schema_from_reading():
    reading = Reading(
        value=4.2, angle=137.5, confidence=0.6, stale=False,
        timestamp=123.0, frame_seq=9,
    )
    schema = ReadingSchema.from_reading(reading)
    assert schema.value == 4.2
    assert schema.frame_seq == 9
    assert schema.stale is False
