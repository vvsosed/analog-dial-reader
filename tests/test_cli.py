"""Tests for the command-line interface: argument parsing and error exits."""

import pytest

from analog_dial_reader.camera import CameraError
from analog_dial_reader.cli import build_parser, main
from analog_dial_reader.config import CalibrationConfig


def test_run_defaults():
    args = build_parser().parse_args(["run"])
    assert args.command == "run"
    assert args.config  # has a default path


def test_calibrate_device_override():
    args = build_parser().parse_args(["calibrate", "--device", "3"])
    assert args.command == "calibrate"
    assert args.device == 3


def test_calibrate_default_device():
    args = build_parser().parse_args(["calibrate"])
    assert args.device == 2


def test_subcommand_is_required():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_serve_defaults():
    args = build_parser().parse_args(["serve"])
    assert args.command == "serve"
    assert args.host == "127.0.0.1"
    assert args.port == 8000
    assert args.device is None
    assert args.config  # has a default path


def test_serve_overrides():
    args = build_parser().parse_args(
        ["serve", "--device", "0", "--host", "0.0.0.0", "--port", "9000"]
    )
    assert args.device == 0
    assert args.host == "0.0.0.0"
    assert args.port == 9000


def test_serve_mqtt_defaults():
    args = build_parser().parse_args(["serve"])
    assert args.mqtt_enabled is True
    assert args.mqtt_host == "localhost"
    assert args.mqtt_port == 1883
    assert args.mqtt_topic == "vacuum-pump/dial-reader/reading"
    assert args.mqtt_interval == 1.0


def test_serve_no_mqtt_flag():
    args = build_parser().parse_args(["serve", "--no-mqtt"])
    assert args.mqtt_enabled is False


def test_serve_mqtt_overrides():
    args = build_parser().parse_args(
        [
            "serve",
            "--mqtt-host", "broker.local",
            "--mqtt-port", "8883",
            "--mqtt-topic", "custom/topic",
            "--mqtt-interval", "2.5",
        ]
    )
    assert args.mqtt_host == "broker.local"
    assert args.mqtt_port == 8883
    assert args.mqtt_topic == "custom/topic"
    assert args.mqtt_interval == 2.5


# --- errors a user can cause are reported in one line, not as a traceback ---


class _NoCamera:
    """Stands in for V4L2Camera on a machine where the device is missing."""

    def __init__(self, device_index: int) -> None:
        self._device_index = device_index

    def __enter__(self):
        raise CameraError(f"could not open V4L2 device /dev/video{self._device_index}")

    def __exit__(self, *exc_info: object) -> None:
        pass


def _exit_message(argv: list[str]) -> str:
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code not in (0, None)  # a failing exit status
    return str(exit_info.value.code)


def _write_calibration(path, device_index: int) -> None:
    CalibrationConfig(
        center=(320, 240), radius=160, inner_radius=20,
        min_angle=225.0, max_angle=-45.0, min_value=0.0, max_value=10.0,
        sweep_clockwise=True, device_index=device_index,
    ).save(path)


def test_run_without_a_calibration_file_exits_with_a_message(tmp_path):
    missing = tmp_path / "nowhere" / "calibration.json"

    assert str(missing) in _exit_message(["run", "--config", str(missing)])


def test_run_with_an_unusable_calibration_file_exits_with_a_message(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text("{ not json")

    assert str(path) in _exit_message(["run", "--config", str(path)])


def test_run_exits_with_a_message_when_the_camera_cannot_be_opened(tmp_path, monkeypatch):
    path = tmp_path / "calibration.json"
    _write_calibration(path, device_index=7)
    monkeypatch.setattr("analog_dial_reader.app.V4L2Camera", _NoCamera)

    assert "/dev/video7" in _exit_message(["run", "--config", str(path)])


def test_calibrate_exits_with_a_message_when_the_camera_cannot_be_opened(tmp_path, monkeypatch):
    monkeypatch.setattr("analog_dial_reader.calibrate.V4L2Camera", _NoCamera)

    message = _exit_message(
        ["calibrate", "--device", "7", "--config", str(tmp_path / "calibration.json")]
    )

    assert "/dev/video7" in message
