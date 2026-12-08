"""Integration tests for the HTTP API.

These exercise the route wiring with a fake, cameraless capture worker and a
pre-seeded shared state, so no real device or display is needed.
"""

import pytest
from fastapi.testclient import TestClient

from analog_dial_reader.config import CalibrationConfig
from analog_dial_reader.server.app_factory import create_app
from analog_dial_reader.server.state import ConfigStore, GaugeState, Reading


class FakeWorker:
    """Stands in for CaptureWorker: no thread, no camera; records reloads."""

    def __init__(self) -> None:
        self.started = False
        self.reloads = 0
        self.camera_open = True
        self.fps = 12.0

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False

    def reload_config(self) -> None:
        self.reloads += 1


class FakeMqttPublisher:
    """Stands in for MqttPublisher: no socket, no broker; records lifecycle."""

    def __init__(self) -> None:
        self.started = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False


def _config() -> CalibrationConfig:
    return CalibrationConfig(
        center=(320, 240), radius=160, inner_radius=20,
        min_angle=225.0, max_angle=-45.0, min_value=0.0, max_value=10.0,
        sweep_clockwise=True, device_index=2, needle_polarity="auto",
        smoothing_window=5,
    )


def _make_client(*, config: CalibrationConfig | None, tmp_path):
    state = GaugeState()
    state.publish(
        reading=Reading(
            value=4.2, angle=130.0, confidence=0.7, stale=False,
            timestamp=1.0, frame_seq=3,
        ),
        jpeg=b"\xff\xd8rawjpeg\xff\xd9",
        overlay_jpeg=None,
        shape=(480, 640),
    )
    store = ConfigStore(config, tmp_path / "calibration.json")
    worker = FakeWorker()
    app = create_app(
        gauge_state=state, config_store=store, worker=worker, mqtt_enabled=False,
    )
    client = TestClient(app)
    return client, store, worker


def test_reading_endpoint(tmp_path):
    client, _, worker = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.get("/api/reading")
    assert resp.status_code == 200
    body = resp.json()
    assert body["value"] == 4.2
    assert body["frame_seq"] == 3
    assert body["stale"] is False
    assert worker.started is False  # lifespan stopped it on context exit


def test_config_get_404_when_uncalibrated(tmp_path):
    client, _, _ = _make_client(config=None, tmp_path=tmp_path)
    with client:
        resp = client.get("/api/config")
    assert resp.status_code == 404


def test_config_get_returns_config(tmp_path):
    client, _, _ = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.get("/api/config")
    assert resp.status_code == 200
    assert resp.json()["center"] == [320, 240]


def test_config_put_updates_and_reloads(tmp_path):
    client, store, worker = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.put("/api/config", json={"min_value": 2.5})
    assert resp.status_code == 200
    assert resp.json()["min_value"] == 2.5
    assert store.get().min_value == 2.5
    assert worker.reloads == 1
    # Persisted to disk.
    assert CalibrationConfig.load(store.path).min_value == 2.5


def test_config_put_409_when_uncalibrated(tmp_path):
    client, _, worker = _make_client(config=None, tmp_path=tmp_path)
    with client:
        resp = client.put("/api/config", json={"min_value": 2.5})
    assert resp.status_code == 409
    assert worker.reloads == 0


def test_calibrate_creates_config_and_reloads(tmp_path):
    client, store, worker = _make_client(config=None, tmp_path=tmp_path)
    with client:
        resp = client.post(
            "/api/calibrate",
            json={
                "center": [200, 200],
                "min_tick": [200, 350],
                "max_tick": [350, 200],
                "min_value": 0.0,
                "max_value": 100.0,
                "sweep_clockwise": True,
            },
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["radius"] == 150
    assert store.get() is not None
    assert worker.reloads == 1
    assert CalibrationConfig.load(store.path).max_value == 100.0


def test_calibrate_rejects_bad_polarity(tmp_path):
    client, _, _ = _make_client(config=None, tmp_path=tmp_path)
    with client:
        resp = client.post(
            "/api/calibrate",
            json={
                "center": [200, 200], "min_tick": [200, 350], "max_tick": [350, 200],
                "min_value": 0.0, "max_value": 100.0, "needle_polarity": "rainbow",
            },
        )
    assert resp.status_code == 422


def test_calibrate_rejects_coincident_points_without_saving(tmp_path):
    client, store, worker = _make_client(config=None, tmp_path=tmp_path)
    with client:
        resp = client.post(
            "/api/calibrate",
            json={
                "center": [200, 200], "min_tick": [200, 200], "max_tick": [200, 200],
                "min_value": 0.0, "max_value": 100.0,
            },
        )
    assert resp.status_code == 422
    assert store.get() is None
    assert not store.path.exists()  # nothing unusable was persisted
    assert worker.reloads == 0


def test_config_put_rejects_inner_radius_beyond_radius(tmp_path):
    client, store, worker = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.put("/api/config", json={"inner_radius": 500})  # radius is 160
    assert resp.status_code == 422
    assert store.get().inner_radius == 20  # unchanged
    assert not store.path.exists()
    assert worker.reloads == 0


def test_frame_jpg_returns_bytes(tmp_path):
    client, _, _ = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.get("/api/frame.jpg")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.content.startswith(b"\xff\xd8")


def test_frame_jpg_503_when_overlay_absent(tmp_path):
    client, _, _ = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.get("/api/frame.jpg", params={"overlay": "true"})
    assert resp.status_code == 503  # no overlay frame was seeded


def test_health(tmp_path):
    client, _, _ = _make_client(config=_config(), tmp_path=tmp_path)
    with client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["camera_open"] is True
    assert body["config_loaded"] is True
    assert body["frame_shape"] == [480, 640]


def test_mqtt_publisher_started_and_stopped_by_lifespan(tmp_path):
    state = GaugeState()
    store = ConfigStore(None, tmp_path / "calibration.json")
    publisher = FakeMqttPublisher()
    app = create_app(
        gauge_state=state, config_store=store, worker=FakeWorker(),
        mqtt_publisher=publisher,
    )
    client = TestClient(app)
    with client:
        assert publisher.started is True
    assert publisher.started is False


def test_mqtt_disabled_means_no_publisher(tmp_path):
    state = GaugeState()
    store = ConfigStore(None, tmp_path / "calibration.json")
    app = create_app(
        gauge_state=state, config_store=store, worker=FakeWorker(),
        mqtt_enabled=False,
    )
    assert app.state.mqtt_publisher is None
