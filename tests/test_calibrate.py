"""Tests for the stdin prompts of the desktop calibration tool.

The camera/window parts of ``calibrate.py`` need a real device and display;
only the pure prompt helpers are exercised here.
"""

from analog_dial_reader import calibrate


def test_ask_polarity_reprompts_until_valid(monkeypatch):
    answers = iter(["drak", "LIGHT"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))

    assert calibrate._ask_polarity() == "light"


def test_ask_polarity_defaults_to_auto_on_empty_answer(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "")

    assert calibrate._ask_polarity() == "auto"
