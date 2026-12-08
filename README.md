# analog-dial-reader

Read an analog pressure gauge from a V4L2 camera using classical computer vision
(OpenCV + numpy). The needle is detected by a radial sweep and its angle is mapped
to the gauge's value range.

There are two ways to run it:

- **`serve`** — a headless backend (camera + detection loop) with a web UI for
  calibrating and watching the reading from a browser. Recommended, and the only
  option if the camera machine has no display.
- **`calibrate`** — the original desktop calibration tool; opens a local OpenCV
  window, so it needs a display.
- **`run`** — a text-mode live reading loop that prints the value to the terminal
  (no GUI), handy for a quick headless check without the browser.

## Requirements

- Python ≥ 3.11
- [uv](https://docs.astral.sh/uv/)
- A V4L2 camera (default `/dev/video2`)

## Setup

```bash
uv sync
```

## Usage (web UI)

```bash
uv run dial-reader serve                       # http://127.0.0.1:8000
uv run dial-reader serve --device 2 --port 8000
uv run dial-reader serve --host 0.0.0.0        # reachable on the LAN
```

The server owns the camera and runs the detection loop on a background thread; the
browser only talks to its HTTP API. Open the URL and use the three tabs:

- **Live** — the annotated feed plus the current value, confidence, and a
  live/stale indicator. Until the gauge is calibrated it shows the plain camera
  feed.
- **Calibrate** — click the **center**, **min tick**, then **max tick** directly on
  the feed, fill in the values/polarity/sweep form, and save. The new calibration is
  applied immediately and persisted to `config/calibration.json`.
- **Config** — view and edit the saved calibration field-by-field.

The server starts even with no calibration file yet, so you can calibrate entirely
from the browser. Key API endpoints: `GET /api/reading`, `GET|PUT /api/config`,
`POST /api/calibrate`, `GET /api/stream?overlay=0|1` (MJPEG), `GET /api/frame.jpg`
(single snapshot, for freeze-and-click), `GET /api/health`.

A reading carries `stale: true` whenever it is not a fresh measurement — the needle
was not found in the latest frame, or the camera stopped delivering frames. The last
value is kept; `timestamp` tells when the gauge was last actually seen.

## Usage (command-line tools)

### 1. Calibrate (once)

```bash
uv run dial-reader calibrate            # uses /dev/video2 by default
uv run dial-reader calibrate --device 2 # explicit device index
```

A window opens on the live feed. Click, in order:

1. the **dial center** (the needle pivot)
2. the **min tick** (where the needle sits at the minimum value)
3. the **max tick** (maximum value)

Then answer the prompts (min/max values, hub radius, sweep direction, needle
polarity). The calibration is written to `config/calibration.json`, and a live
preview overlay opens so you can confirm it. Press `q` to finish.

### 2. Run (live reading)

```bash
uv run dial-reader run
```

Prints the reading to the terminal — a line only when it changes (the value to 2
decimals, or the live/stale state), e.g. `value=3.42  angle=142.7°  conf=0.91  live`.
No window. Press `Ctrl-C` to quit. (For a GUI, use `serve` and the web UI.)

## MQTT publishing

While running `serve`, the backend also publishes the live reading to the
local MQTT broker every `--mqtt-interval` seconds (default 1.0s):

- **Topic:** `vacuum-pump/dial-reader/reading` (override with `--mqtt-topic`)
- **Payload:** JSON, the same shape as `GET /api/reading` — `value`, `angle`,
  `confidence`, `stale`, `timestamp`, `frame_seq`.
- **QoS 0, retained** — a subscriber connecting later immediately gets the
  last published reading instead of waiting for the next tick.
- **Broker:** `localhost:1883` by default (`--mqtt-host`/`--mqtt-port`);
  disable entirely with `--no-mqtt`.

If the broker is unreachable at startup or drops mid-run, the camera and
HTTP API are unaffected — publishing is skipped (not queued) until the
connection comes back on its own.

The retained message never outlives the server as a "live" reading. On a clean
shutdown one last message is published with `stale: true` (the value is kept).
If the server disappears without one — crash, power loss, network — the broker
publishes the registered last-will message instead: `stale: true` with
`value: null`, once it notices the dead connection (within the MQTT keep-alive,
60 s by default).

## How it works

| Module        | Responsibility                                         |
|---------------|--------------------------------------------------------|
| `camera.py`   | V4L2 capture wrapper (`cv2.VideoCapture(i, CAP_V4L2)`) |
| `detector.py` | needle mask + radial sweep → needle angle              |
| `gauge.py`    | needle angle → gauge value (handles sweep direction)   |
| `geometry.py` | point ↔ angle conversions                              |
| `smoothing.py`| running-median temporal smoothing                      |
| `config.py`   | `CalibrationConfig` schema + JSON load/save (data contract) |
| `calibrate.py`| interactive calibration tool                           |
| `overlay.py`  | draw ROI / ticks / needle / value                      |
| `pipeline.py` | pure per-frame processing + config-from-points         |
| `app.py`      | live read loop (text output to terminal)               |
| `server/`     | FastAPI backend: capture thread, shared state, API, UI |
| `server/mqtt_publisher.py` | timer-driven MQTT publish of the latest reading |
| `cli.py`      | `calibrate` / `run` / `serve` subcommands              |

The `serve` backend reuses the same pure core: a single daemon thread owns the
camera and calls `pipeline.process_frame`, publishing the latest JPEG + reading into
a thread-safe `GaugeState`; HTTP handlers only read that state.

## Development

```bash
uv run pytest
uv run ruff check
```

The pure logic (angle→value mapping, needle detection against synthetic gauge
images, geometry, smoothing, config round-trip) is unit-tested. The camera and GUI
layers are thin and verified by running the app on a real device.

GitHub Actions runs the lint and the same suite on every pull request and on pushes
to `main` (`.github/workflows/tests.yml`).
