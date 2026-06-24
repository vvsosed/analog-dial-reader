# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

This project is managed with **uv**.

```bash
uv sync                                    # create/refresh the environment
uv run pytest                              # run all tests
uv run pytest tests/test_gauge.py          # single file
uv run pytest tests/test_gauge.py::test_midpoint_angle_maps_to_mid_value  # single test
uv run pytest -k radial                     # by keyword

uv run dial-reader calibrate [--device N] [--config PATH]   # interactive calibration
uv run dial-reader run [--config PATH]                      # live reading window
```

The console script `dial-reader` maps to `analog_dial_reader.cli:main`; `python -m analog_dial_reader` is equivalent.

## Architecture

A classical-CV pipeline that reads an analog gauge from a V4L2 camera. The live data flow (`app.py`):

```
V4L2Camera.read() → detect_needle_angle() → GaugeModel.value() → ReadingSmoother.update() → overlay.draw() → cv2.imshow
```

The pieces communicate through two contracts that matter more than any individual file:

**1. The angle convention is the shared language of the whole system.** Angles are degrees in *math convention*: `0° = east, counter-clockwise positive`, computed as `atan2(-(y - cy), x - cx)` (image-y is negated so "up" is +90°). Every module that touches angles — `detector.py` (produces them), `gauge.py` (maps them to values), `geometry.py` (`point_to_angle`/`angle_to_point`), `overlay.py` (draws them), and `tests/synthetic.py` (the test gauge generator) — must agree on this. If detection seems mirrored or rotated, suspect a convention mismatch here first. The same convention is what lets the synthetic-gauge tests be meaningful.

**2. `CalibrationConfig` (config.py) is the persisted data contract between calibration and reading.** `calibrate.py` produces it (from three clicked points + prompts) and writes JSON; `app.py` loads it and builds a `GaugeModel` from it. Center round-trips as a tuple (JSON has no tuple type — `load()` restores it). The file is machine/gauge-specific and gitignored (`config/calibration.json`).

**Detection (`detector.py`)** is a *radial sweep*, not a Hough line: threshold the dial into a binary needle mask within an annulus (`inner_radius`..`radius`, excluding the hub), then for every angle sum the masked pixels along the outward ray; the strongest ray is the needle. This recovers the full 0–360° direction (a Hough line is ambiguous mod 180°). `polarity="auto"` picks dark-vs-light by whichever mask has *fewer* foreground pixels in the annulus (the needle is sparse). Returns `None` below `min_confidence`.

**Value mapping (`gauge.py`)** interpolates the needle angle along the arc from `min_angle`→`max_angle`, honoring `sweep_clockwise`. Angles outside the live arc fall in the *dead zone* and are clamped to the nearer end. This is pure and is the main unit-test target.

## Testing approach

Pure logic (`gauge`, `detector`, `geometry`, `smoothing`, `config`) is unit-tested; `detector` is exercised against synthetic gauge images from `tests/synthetic.py`. The camera and OpenCV-GUI layers (`camera.py`, `overlay.py`'s window callers, `calibrate.py`, `app.py`) are intentionally thin and verified by running the app on a real device, not unit-tested — `tests/test_imports.py` only smoke-imports them. New CV/mapping logic belongs in a pure, testable function; keep device/GUI code out of it. `cli.py` imports `calibrate`/`app` lazily inside `main()` so `build_parser()` and tests never require a camera or display.
