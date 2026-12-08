"""Tests for the capture loop's handling of a camera that goes away.

The real V4L2 camera is replaced by a fake, so the loop itself -- the part that
decides what the rest of the system is told -- runs for real on its own thread.
"""

from __future__ import annotations

import time
from dataclasses import replace

import pytest

from analog_dial_reader.camera import CameraError
from analog_dial_reader.config import CalibrationConfig
from analog_dial_reader.server.capture import CaptureWorker
from analog_dial_reader.server.state import ConfigStore, GaugeState

from .synthetic import synthetic_gauge

_WORKING_DEVICE = 2
_MISSING_DEVICE = 9


class FakeCamera:
    """A camera on ``_WORKING_DEVICE`` that can be unplugged mid-run."""

    def __init__(self, device_index: int, *, unplug_after: int | None) -> None:
        self._device_index = device_index
        self._frames_left = unplug_after

    def open(self) -> FakeCamera:
        if self._device_index != _WORKING_DEVICE:
            raise CameraError(f"no such device {self._device_index}")
        return self

    def read(self):
        if self._frames_left is not None:
            if self._frames_left == 0:
                raise CameraError("unplugged")
            self._frames_left -= 1
        time.sleep(0.002)  # pace the loop like a (very fast) real camera
        return synthetic_gauge(90.0)  # 400x400, needle straight up

    def release(self) -> None:
        pass


def _config() -> CalibrationConfig:
    # 0..10 over a 270 degree clockwise arc from 225 to -45: straight up (90
    # degrees) is exactly half way, so the gauge reads 5.0.
    return CalibrationConfig(
        center=(200, 200), radius=180, inner_radius=20,
        min_angle=225.0, max_angle=-45.0, min_value=0.0, max_value=10.0,
        sweep_clockwise=True, device_index=_WORKING_DEVICE,
    )


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


@pytest.fixture
def state() -> GaugeState:
    return GaugeState()


def test_reading_goes_stale_when_the_camera_stops_delivering_frames(state, tmp_path):
    store = ConfigStore(_config(), tmp_path / "calibration.json")
    opened: list[FakeCamera] = []

    def camera_factory(device_index: int) -> FakeCamera:
        # Only the first camera delivers frames. After it is unplugged the
        # device node still opens, but no frame ever comes out of it.
        cam = FakeCamera(device_index, unplug_after=0 if opened else 3)
        opened.append(cam)
        return cam

    worker = CaptureWorker(state, store, camera_factory=camera_factory)
    worker.start()
    try:
        assert _wait_until(lambda: state.latest_reading().frame_seq == 3)
        assert _wait_until(lambda: state.latest_reading().stale)
        reading = state.latest_reading()
        assert reading.value == pytest.approx(5.0)
        assert reading.angle is None
        assert reading.confidence is None
        assert reading.frame_seq == 3
        assert worker.fps == 0.0
    finally:
        worker.stop()


def test_reading_goes_stale_when_the_new_device_cannot_be_opened(state, tmp_path):
    store = ConfigStore(_config(), tmp_path / "calibration.json")
    worker = CaptureWorker(
        state, store,
        camera_factory=lambda device_index: FakeCamera(device_index, unplug_after=None),
    )
    worker.start()
    try:
        assert _wait_until(lambda: state.latest_reading().value is not None)
        assert state.latest_reading().stale is False

        store.set(replace(_config(), device_index=_MISSING_DEVICE), save=False)
        worker.reload_config()

        assert _wait_until(lambda: state.latest_reading().stale)
        assert state.latest_reading().value == pytest.approx(5.0)
        assert worker.camera_open is False
    finally:
        worker.stop()


def _endless_camera(device_index: int) -> FakeCamera:
    return FakeCamera(device_index, unplug_after=None)


def test_overlay_stream_shows_the_plain_frame_before_calibration(state, tmp_path):
    # The Live tab watches the overlay stream. Without a calibration there is
    # nothing to draw, but the viewer must still see the camera.
    store = ConfigStore(None, tmp_path / "calibration.json")
    worker = CaptureWorker(
        state, store, device_override=_WORKING_DEVICE, camera_factory=_endless_camera
    )
    state.add_overlay_viewer()
    worker.start()
    try:
        assert _wait_until(lambda: state.latest_jpeg(overlay=True) is not None)
        # Every frame from the fake camera is the same image, so "the plain
        # frame" is a byte-for-byte comparison.
        assert state.latest_jpeg(overlay=True) == state.latest_jpeg(overlay=False)
    finally:
        worker.stop()


def test_overlay_stream_is_annotated_once_calibrated(state, tmp_path):
    store = ConfigStore(_config(), tmp_path / "calibration.json")
    worker = CaptureWorker(state, store, camera_factory=_endless_camera)
    state.add_overlay_viewer()
    worker.start()
    try:
        assert _wait_until(lambda: state.latest_jpeg(overlay=True) is not None)
        assert state.latest_jpeg(overlay=True) != state.latest_jpeg(overlay=False)
    finally:
        worker.stop()
