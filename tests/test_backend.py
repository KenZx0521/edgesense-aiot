import json
from pathlib import Path

import pytest

from backend.api import app
from backend.store import SCHEMAS, TOPIC, ingest
from sim.checks import telemetry


def test_api_only_exposes_get():
    paths = app.openapi()["paths"]
    assert all(set(methods) == {"get"} for methods in paths.values())
    assert "/v1/devices/{device_id}/latest" in paths
    assert "/v1/decisions/{cmd_id}" in paths


def test_board_vectors_match_contract():
    seen = set()
    for line in Path("tests/vectors/phase3-board.jsonl").read_text().splitlines():
        row = json.loads(line)
        device, kind = TOPIC.fullmatch(row["topic"]).groups()
        assert device == "h753zi"
        data = row["payload"]
        msg = SCHEMAS[kind].model_validate(json.loads(data) if kind == "cmd" else data)
        assert msg.run_id in (5, 9)
        seen.add(kind)
    assert seen == {"cycle", "telemetry", "cmd", "ack"}


@pytest.mark.parametrize("field,value", [
    ("run_id", True), ("run_id", 0), ("seq", -1), ("seq", 2**32),
    ("sec", 60), ("sec", 0.1), ("historical", "false"), ("uptime_ms", -1),
    ("interval_ms", 0), ("means", [1, 2]), ("means", [float("inf")]*6),
])
def test_reject_before_db(field, value):
    with pytest.raises(ValueError):
        ingest(None, "edgesense/v1/alpha/telemetry", dict(telemetry(1, 1), **{field: value}))


@pytest.mark.parametrize("topic", ["edgesense/v1/a/b/telemetry", "edgesense/v1/+/cycle",
                                    "edgesense/v1/alpha/unknown", "edgesense/v2/a/status"])
def test_invalid_topic(topic):
    with pytest.raises(ValueError):
        ingest(None, topic, {})


@pytest.mark.parametrize("changes", [
    {"features": [0]*24}, {"missing_seconds": []}, {"missing_seconds": [60]},
    {"missing_seconds": [1,1], "missing_count": 2}, {"complete": True},
    {"complete": True, "missing_seconds": [], "missing_count": 0},
    {"complete": True, "missing_seconds": [], "missing_count": 0,
     "feature_version": 1, "features": [0]*23},
])
def test_invalid_cycle(changes):
    data = dict(seq=1, run_id=2, cycle_id=1, uptime_ms=60000, complete=False,
                missing_seconds=[24], missing_count=1)
    with pytest.raises(ValueError):
        ingest(None, "edgesense/v1/a/cycle", dict(data, **changes))
