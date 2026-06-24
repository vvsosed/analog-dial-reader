# analog-dial-reader

Read an analog pressure gauge from a V4L2 camera using classical computer vision
(OpenCV + numpy). The needle is detected by a radial sweep and its angle is mapped
to the gauge's value range. A live overlay window shows the detected needle and the
current reading.

## Requirements

- Python ≥ 3.11
- [uv](https://docs.astral.sh/uv/)
- A V4L2 camera (default `/dev/video2`)

## Setup

```bash
uv sync
```

## Usage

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

A window shows the camera feed with the detected needle and value drawn on it.
Press `q` to quit.

## How it works

| Module        | Responsibility                                         |
|---------------|--------------------------------------------------------|
| `camera.py`   | V4L2 capture wrapper (`cv2.VideoCapture(i, CAP_V4L2)`) |
| `detector.py` | needle mask + radial sweep → needle angle              |
| `gauge.py`    | needle angle → gauge value (handles sweep direction)   |
| `geometry.py` | point ↔ angle conversions                              |
| `smoothing.py`| running-median temporal smoothing                      |
| `calibrate.py`| interactive calibration tool                           |
| `overlay.py`  | draw ROI / ticks / needle / value                      |
| `app.py`      | live read loop                                         |
| `cli.py`      | `calibrate` / `run` subcommands                        |

## Development

```bash
uv run pytest
```

The pure logic (angle→value mapping, needle detection against synthetic gauge
images, geometry, smoothing, config round-trip) is unit-tested. The camera and GUI
layers are thin and verified by running the app on a real device.
