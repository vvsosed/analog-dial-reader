"""Unit tests for MqttPublisher: publish cadence, connection-state skip,
start/stop lifecycle — all against a fake client, no real socket or broker."""

from __future__ import annotations

import json
import time

import pytest

from analog_dial_reader.server.mqtt_publisher import MqttPublisher
from analog_dial_reader.server.state import GaugeState, Reading

_TOPIC = "vacuum-pump/dial-reader/reading"


class FakeMqttClient:
    """Stands in for paho.mqtt.client.Client: no socket, no real broker."""

    def __init__(self, *, connected: bool = True) -> None:
        self.connected = connected
        self.connect_calls: list[tuple[str, int]] = []
        self.publish_calls: list[tuple[str, str, int, bool]] = []
        self.will_calls: list[tuple[str, str, int, bool]] = []
        # Order of the calls whose sequence is part of the MQTT contract.
        self.events: list[str] = []
        self.loop_started = False
        self.loop_stopped = False
        self.disconnected = False

    def will_set(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.will_calls.append((topic, payload, qos, retain))
        self.events.append("will_set")

    def connect_async(self, host: str, port: int) -> None:
        self.connect_calls.append((host, port))
        self.events.append("connect_async")

    def loop_start(self) -> None:
        self.loop_started = True

    def loop_stop(self) -> None:
        self.loop_stopped = True

    def disconnect(self) -> None:
        self.disconnected = True
        self.events.append("disconnect")

    def is_connected(self) -> bool:
        return self.connected

    def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.publish_calls.append((topic, payload, qos, retain))
        self.events.append("publish")


def _seeded_state() -> GaugeState:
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
    return state


def test_publishes_reading_at_each_tick():
    client = FakeMqttClient(connected=True)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    time.sleep(0.15)
    publisher.stop()

    assert client.connect_calls == [("localhost", 1883)]
    assert client.loop_started is True
    assert len(client.publish_calls) >= 2  # ~7 ticks expected in 0.15s at 0.02s interval

    topic, payload, qos, retain = client.publish_calls[0]
    assert topic == _TOPIC
    assert qos == 0
    assert retain is True
    body = json.loads(payload)
    assert body["value"] == 4.2
    assert body["angle"] == 130.0
    assert body["confidence"] == 0.7
    assert body["stale"] is False
    assert body["frame_seq"] == 3


def test_skips_publish_when_disconnected():
    client = FakeMqttClient(connected=False)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    time.sleep(0.1)
    publisher.stop()

    assert client.publish_calls == []


def test_stop_tears_down_client():
    client = FakeMqttClient(connected=True)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    time.sleep(0.05)
    publisher.stop()

    assert client.loop_stopped is True
    assert client.disconnected is True


def test_registers_a_stale_last_will_before_connecting():
    # If the process dies without a clean shutdown, the broker publishes the
    # will in place of the retained reading. It has to be registered before
    # the connection is made, and it cannot know the last value.
    client = FakeMqttClient(connected=True)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    publisher.stop()

    assert len(client.will_calls) == 1
    topic, payload, qos, retain = client.will_calls[0]
    assert topic == _TOPIC
    assert qos == 0
    assert retain is True
    assert json.loads(payload) == {
        "value": None, "angle": None, "confidence": None,
        "stale": True, "timestamp": 0.0, "frame_seq": 0,
    }
    assert client.events.index("will_set") < client.events.index("connect_async")


def test_stop_leaves_a_stale_retained_reading_behind():
    # After a clean shutdown the retained message must not keep announcing the
    # last reading as live to whoever subscribes next.
    client = FakeMqttClient(connected=True)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    time.sleep(0.05)
    publisher.stop()

    topic, payload, qos, retain = client.publish_calls[-1]
    assert topic == _TOPIC
    assert qos == 0
    assert retain is True
    assert json.loads(payload) == {
        "value": 4.2, "angle": None, "confidence": None,
        "stale": True, "timestamp": 1.0, "frame_seq": 3,
    }
    assert client.events[-2:] == ["publish", "disconnect"]


def test_start_is_idempotent():
    client = FakeMqttClient(connected=True)
    publisher = MqttPublisher(
        _seeded_state(), host="localhost", port=1883,
        topic=_TOPIC, interval=0.02, client=client,
    )
    publisher.start()
    publisher.start()  # second call must not spawn a second thread/connection
    time.sleep(0.05)
    publisher.stop()

    assert client.connect_calls == [("localhost", 1883)]


@pytest.mark.parametrize("bad_interval", [0, -1.0])
def test_rejects_non_positive_interval(bad_interval):
    with pytest.raises(ValueError):
        MqttPublisher(
            _seeded_state(), host="localhost", port=1883,
            topic=_TOPIC, interval=bad_interval, client=FakeMqttClient(),
        )
