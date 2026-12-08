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
uv run ruff check                           # lint (CI runs this before the tests)

uv run dial-reader calibrate [--device N] [--config PATH]   # interactive calibration (cv2 window)
uv run dial-reader run [--config PATH]                      # live reading (text output to terminal)
uv run dial-reader serve [--config PATH] [--device N] [--host H] [--port P]  # headless backend + web UI (default 127.0.0.1:8000)
```

The console script `dial-reader` maps to `analog_dial_reader.cli:main`; `python -m analog_dial_reader` is equivalent.

## Architecture

A classical-CV pipeline that reads an analog gauge from a V4L2 camera. The per-frame core — detect → map → smooth — lives in `pipeline.process_frame` (`detect_needle_angle()` → `GaugeModel.value()` → `ReadingSmoother.update()`), and two front-ends drive that same core:

```
desktop (app.py):   V4L2Camera.read() → process_frame() → print (text, on change)
server  (server/):  capture thread: V4L2Camera.read() → process_frame() → cv2.imencode
                    → GaugeState (latest JPEG + immutable Reading) ← FastAPI handlers / browser UI
```

The pieces communicate through two contracts that matter more than any individual file:

**1. The angle convention is the shared language of the whole system.** Angles are degrees in *math convention*: `0° = east, counter-clockwise positive`, computed as `atan2(-(y - cy), x - cx)` (image-y is negated so "up" is +90°). Every module that touches angles — `detector.py` (produces them), `gauge.py` (maps them to values), `geometry.py` (`point_to_angle`/`angle_to_point`), `overlay.py` (draws them), and `tests/synthetic.py` (the test gauge generator) — must agree on this. If detection seems mirrored or rotated, suspect a convention mismatch here first. The same convention is what lets the synthetic-gauge tests be meaningful.

**2. `CalibrationConfig` (config.py) is the persisted data contract between calibration and reading.** `pipeline.config_from_points` builds it from three points plus form fields — `calibrate.py` feeds it clicked points + stdin prompts, the server's `POST /api/calibrate` feeds it browser clicks + form JSON — and it is written to JSON. Consumers load it and build a `GaugeModel`: `app.py` once at startup; the server holds it in a `ConfigStore` it can hot-reload (`PUT /api/config`). Center round-trips as a tuple (JSON has no tuple type — `load()` restores it). The dataclass validates itself in `__post_init__` and raises `ConfigError` (radius ≤ 0, `inner_radius` not in `0..radius`, unknown polarity, …), so every path that builds one — `config_from_points`, `ConfigUpdate.apply_to`, `load()` — refuses an unusable config *before* it is saved: the API answers 422, and `ConfigStore.from_path` logs a warning and starts uncalibrated when the file on disk is unusable. The file (`config/calibration.json`) is machine/gauge-specific. It is deliberately *not* gitignored, so a calibration can be committed when that is wanted — which also means a blanket `git add -A` picks it up.

**Detection (`detector.py`)** is a *radial sweep*, not a Hough line: threshold the dial into a binary needle mask within an annulus (`inner_radius`..`radius`, excluding the hub) — the Otsu level is computed from the annulus pixels only, so whatever surrounds the dial in the frame cannot skew it — then for every angle sum the masked pixels along the outward ray; the strongest ray is the needle, and the centroid of the response above half its peak (`_peak_offset`) refines that direction well below the 1° sweep step. This recovers the full 0–360° direction (a Hough line is ambiguous mod 180°). `polarity="auto"` picks dark-vs-light by whichever mask has *fewer* foreground pixels in the annulus (the needle is sparse). Returns `None` below `min_confidence`.

**Value mapping (`gauge.py`)** interpolates the needle angle along the arc from `min_angle`→`max_angle`, honoring `sweep_clockwise`. Angles outside the live arc fall in the *dead zone* and are clamped to the nearer end. This is pure and is the main unit-test target.

**Server threading (`server/`)** — `cv2.VideoCapture` is single-consumer and `read()`/detect block, so a single daemon `CaptureWorker` thread is the *sole* camera owner and the only caller of `detect_needle_angle`; HTTP handlers never touch the camera — they only read the shared `GaugeState`. Only immutable values cross the thread boundary: encoded JPEG `bytes` and a frozen `Reading` (the mutable frame `ndarray` stays in the thread). Device-change and config reload happen *inside* the loop via a flag (`reload_config()` just sets it), never from a request handler, so the camera is reopened race-free. When the camera stops delivering frames (read fails, or a device cannot be opened) the loop calls `GaugeState.mark_stale()`, so HTTP and MQTT consumers stop seeing the last value as live. `MqttPublisher` (`server/mqtt_publisher.py`) is a second read-only consumer of `GaugeState`, alongside the HTTP handlers — it runs its own timer thread and never touches the camera or the capture loop either. Because the topic is retained, it also makes sure the last message is never a stale "live" one: `stop()` publishes a final `Reading.as_stale()`, and a last-will (`stale: true`, `value: null`) registered before connecting covers an unclean exit.

## Testing approach

Pure logic (`gauge`, `detector`, `geometry`, `smoothing`, `config`, `pipeline`, and the API `schemas`) is unit-tested; `detector` and `pipeline` are exercised against synthetic gauge images from `tests/synthetic.py`. The HTTP routes are integration-tested with FastAPI's `TestClient` against a fake, cameraless worker plus a pre-seeded `GaugeState` (`tests/test_api.py`) — no real device or display. The camera, OpenCV-GUI, and capture-thread layers (`camera.py`, `overlay.py`'s window callers, `calibrate.py`, `app.py`, `server/capture.py`, `server/runner.py`) are intentionally thin and verified by running the app on a real device, not unit-tested — `tests/test_imports.py` only smoke-imports them. The one exception is the capture loop's camera-loss handling, which `tests/test_capture.py` runs for real against a fake camera injected through `CaptureWorker(camera_factory=...)`. New CV/mapping logic belongs in a pure, testable function; keep device/GUI code out of it. `cli.py` imports `calibrate`/`app`/`server.runner` lazily inside `main()` so `build_parser()` and tests never require a camera, display, or FastAPI/uvicorn.
