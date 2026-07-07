"""Smoke test: the GUI/IO modules import cleanly (no syntax/wiring errors).

These modules drive the camera and OpenCV windows, so they are verified
end-to-end rather than unit-tested; importing them here guards against typos.
"""

import importlib

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "analog_dial_reader.camera",
        "analog_dial_reader.overlay",
        "analog_dial_reader.calibrate",
        "analog_dial_reader.app",
        "analog_dial_reader.cli",
        "analog_dial_reader.__main__",
        "analog_dial_reader.server.state",
        "analog_dial_reader.server.capture",
        "analog_dial_reader.server.schemas",
        "analog_dial_reader.server.routes",
        "analog_dial_reader.server.app_factory",
        "analog_dial_reader.server.runner",
        "analog_dial_reader.server.mqtt_publisher",
    ],
)
def test_module_imports(module):
    assert importlib.import_module(module) is not None
