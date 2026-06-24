"""Tests for CalibrationConfig save/load."""

import pytest

from analog_dial_reader.config import CalibrationConfig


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
