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
