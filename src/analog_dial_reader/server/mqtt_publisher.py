"""Publishes the latest gauge reading to MQTT on a fixed-interval timer.

Deliberately structured like ``CaptureWorker`` (its own daemon thread,
``start()``/``stop()`` lifecycle) but on the *read* side of the existing
rule ``HTTP handlers never touch the camera, they only read GaugeState`` --
this is a second such read-only consumer. It never touches the camera or the
capture loop, and the capture loop never knows it exists.

The reading is published retained, so the topic must not keep saying "live"
once nobody is measuring: on a clean stop a final stale reading is published,
and a last-will message covers the case where the process just disappears.

The MQTT client is injectable (duck-typed to the small subset of
``paho.mqtt.client.Client`` used here) so this module's own logic is
unit-testable without a real socket or broker.
"""

from __future__ import annotations

import threading
from typing import Any

import paho.mqtt.client as mqtt

from .schemas import ReadingSchema
from .state import GaugeState, Reading

# What the broker publishes on our behalf if the connection dies without a
# clean disconnect (crash, power loss, network). It is registered at connect
# time, so it cannot carry the last value -- only "nothing is being measured".
_OFFLINE_READING = Reading(
    value=None, angle=None, confidence=None, stale=True, timestamp=0.0, frame_seq=0
)


def _payload(reading: Reading) -> str:
    return ReadingSchema.from_reading(reading).model_dump_json()


class MqttPublisher:
    """Reads ``GaugeState`` on a timer and publishes it to MQTT."""

    def __init__(
        self,
        state: GaugeState,
        *,
        host: str,
        port: int,
        topic: str,
        interval: float,
        client: Any | None = None,
    ) -> None:
        if interval <= 0:
            raise ValueError(f"interval must be positive, got {interval!r}")
        self._state = state
        self._host = host
        self._port = port
        self._topic = topic
        self._interval = interval
        self._client = client if client is not None else mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="analog-dial-reader",
        )
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        # A will must be registered before connecting.
        self._client.will_set(
            self._topic, _payload(_OFFLINE_READING), qos=0, retain=True
        )
        self._client.connect_async(self._host, self._port)
        self._client.loop_start()
        self._thread = threading.Thread(
            target=self._loop, name="mqtt-publisher", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
        self._thread = None
        if self._client.is_connected():
            # Replace the retained "live" reading before leaving; a clean
            # disconnect does not trigger the will.
            self._publish(self._state.latest_reading().as_stale())
        self._client.loop_stop()
        self._client.disconnect()

    def _publish(self, reading: Reading) -> None:
        self._client.publish(self._topic, _payload(reading), qos=0, retain=True)

    def _loop(self) -> None:
        while not self._stop.is_set():
            if self._client.is_connected():
                self._publish(self._state.latest_reading())
            self._stop.wait(self._interval)
