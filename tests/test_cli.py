"""Tests for the command-line argument parser."""

import pytest

from analog_dial_reader.cli import build_parser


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
