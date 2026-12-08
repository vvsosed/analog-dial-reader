"""Tests for the thread-shared state objects in ``server/state.py``."""

import json
import logging

import pytest

from analog_dial_reader.server.state import ConfigStore, GaugeState, Reading


@pytest.mark.parametrize(
    "text",
    [
        "{ not json",  # truncated write or hand-edit typo
        json.dumps({"center": [1, 2], "radius": 5}),  # written by another version
    ],
    ids=["not-json", "missing-fields"],
)
def test_config_store_starts_uncalibrated_when_file_is_unusable(tmp_path, caplog, text):
    path = tmp_path / "calibration.json"
    path.write_text(text)

    with caplog.at_level(logging.WARNING):
        store = ConfigStore.from_path(path)

    # The server must still come up so the gauge can be recalibrated from the
    # browser; the operator is told, and the file is left for inspection.
    assert store.get() is None
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert path.read_text() == text


def test_mark_stale_keeps_the_last_value_but_stops_calling_it_live():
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

    state.mark_stale()

    # Same shape as a frame with no confident needle: the value is carried
    # forward, but nothing is being measured any more. The timestamp and
    # sequence still say when the gauge was last actually seen.
    assert state.latest_reading() == Reading(
        value=4.2, angle=None, confidence=None, stale=True,
        timestamp=1.0, frame_seq=3,
    )
