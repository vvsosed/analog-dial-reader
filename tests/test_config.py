"""Tests for CalibrationConfig save/load."""

import json
from dataclasses import asdict, replace

import pytest

from analog_dial_reader.config import CalibrationConfig, ConfigError


def make_config() -> CalibrationConfig:
    return CalibrationConfig(
        device_index=2,
        center=(320, 240),
        radius=200,
        inner_radius=30,
        min_angle=225.0,
        max_angle=-45.0,
        min_value=0.0,
        max_value=10.0,
        sweep_clockwise=True,
        needle_polarity="dark",
        smoothing_window=5,
    )


def test_save_load_round_trip(tmp_path):
    config = make_config()
    path = tmp_path / "calibration.json"

    config.save(path)
    loaded = CalibrationConfig.load(path)

    assert loaded == config


def test_center_round_trips_as_tuple(tmp_path):
    config = make_config()
    path = tmp_path / "calibration.json"

    config.save(path)
    loaded = CalibrationConfig.load(path)

    assert isinstance(loaded.center, tuple)
    assert loaded.center == (320, 240)


def test_saved_file_is_human_readable_json(tmp_path):
    config = make_config()
    path = tmp_path / "calibration.json"

    config.save(path)

    text = path.read_text()
    assert '"min_value"' in text
    assert "\n" in text  # pretty-printed, not a single line


def test_load_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        CalibrationConfig.load(tmp_path / "does-not-exist.json")


def test_defaults():
    config = CalibrationConfig(
        center=(100, 100),
        radius=80,
        inner_radius=10,
        min_angle=210.0,
        max_angle=-30.0,
        min_value=0.0,
        max_value=100.0,
        sweep_clockwise=True,
    )

    assert config.device_index == 2
    assert config.needle_polarity == "auto"
    assert config.smoothing_window == 5


@pytest.mark.parametrize(
    "field, value",
    [
        ("radius", 0),  # e.g. all three calibration clicks on one pixel
        ("inner_radius", -1),
        ("inner_radius", 200),  # hub exclusion as large as the dial: nothing left to read
        ("needle_polarity", "drak"),
        ("smoothing_window", 0),
        ("device_index", -1),
    ],
)
def test_invalid_value_is_rejected(field, value):
    with pytest.raises(ConfigError, match=field):
        replace(make_config(), **{field: value})


def _valid_fields() -> dict:
    return asdict(make_config())


@pytest.mark.parametrize(
    "text",
    [
        "{ not json",  # truncated write or hand-edit typo
        "[1, 2, 3]",  # valid JSON, wrong shape
        json.dumps({"center": [1, 2], "radius": 5}),  # fields missing
        json.dumps({**_valid_fields(), "mystery_field": 1}),  # unknown field
        json.dumps({**_valid_fields(), "radius": "wide"}),  # wrong type
        json.dumps({**_valid_fields(), "radius": 0}),  # right shape, unusable value
    ],
    ids=["not-json", "wrong-shape", "missing-fields", "unknown-field", "wrong-type",
         "invalid-value"],
)
def test_load_unusable_file_raises_config_error(tmp_path, text):
    path = tmp_path / "calibration.json"
    path.write_text(text)

    with pytest.raises(ConfigError):
        CalibrationConfig.load(path)
