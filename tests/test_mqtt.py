import json
import subprocess

import pytest

from replay.provision import provision
from replay.verify_mqtt import check_values, means
from replay.uart import vectors


def test_firmware_messages_and_queue(tmp_path):
    exe = tmp_path / "messages"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-iquote", "firmware/src",
                    '-DES_VERSION="0123456789abcdef"', "tests/messages.c",
                    "firmware/src/messages.c", "firmware/src/commands.c", "-o", exe], check=True)
    raw = subprocess.check_output([exe], text=True)
    telemetry, gap, complete, status = map(json.loads, raw.splitlines())
    assert telemetry["historical"] and telemetry["interval_ms"] == 5000
    check_values(telemetry["means"], means(vectors()[0]))
    assert not gap["complete"] and gap["missing_seconds"] == [24, 59]
    assert gap["missing_count"] == 2 and "features" not in gap
    assert complete["complete"] and complete["feature_version"] == 1
    assert complete["missing_seconds"] == [] and complete["missing_count"] == 0
    check_values(complete["features"], [-3.40282347e38] * 24)
    assert status["online"] and status["firmware_version"] == "0123456789abcdef"
    assert status["dropped"] == 2 and status["queue_used"] == 63


@pytest.mark.parametrize("address", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "invalid"])
def test_no_public_broker(tmp_path, address):
    with pytest.raises(ValueError):
        provision(tmp_path, address)


def test_per_build_credentials(tmp_path):
    provision(tmp_path, "192.168.1.10")
    board, observer, controller = (tmp_path / "passwords").read_text().splitlines()
    header = (tmp_path / "mqtt_config.h").read_text()
    assert board in header and observer not in header and controller not in header
    assert len({board, observer, controller}) == 3
    with pytest.raises(FileExistsError):
        provision(tmp_path, "192.168.1.10")


@pytest.mark.parametrize("values", [[1], [1, 2.1], [1, float("nan")]])
def test_reject_incorrect_values(values):
    with pytest.raises(ValueError):
        check_values(values, [1, 2])


def test_physical_evidence_checks(tmp_path, monkeypatch):
    from replay import verify_mqtt as audit
    from replay.uart import encode

    dest = tmp_path / "mqtt-board"
    replay = tmp_path / "7"
    dest.mkdir()
    replay.mkdir()
    version = "0123456789abcdef"
    (tmp_path / "version.txt").write_text(version)
    source = b"".join(encode(2, i // 60 + 1, i % 60, [1.] * 312) for i in range(1800))
    reference = b"2" + b",1,0,1,1" * 6
    monkeypatch.setattr(audit, "checked_file", lambda b, n, m:
                        source if n == "features.bin" else reference)

    def save(path, records):
        path.write_text("".join(json.dumps(dict(received_at="2026-12-19T00:00:00Z", **r))
                                + "\n" for r in records))

    frames = list(audit.live_frames(source, 7))[:120]
    del frames[24]
    save(replay / "uart.jsonl", [
        dict(index=i, run_id=7, version=version, mqtt=1, carrier=1, ip="10.0.0.1")
        for i in range(120) if i != 24])
    (replay / "received.bin").write_bytes(b"".join(
        b"ER" + version.encode() + f + bytes([1, 1, 10, 0, 0, 1]) for f in frames))
    save(dest / "access.jsonl", [
        dict(action=a, code=c) for a, c in (("anonymous", 135), ("own cmd SUBACK", 1),
        ("foreign cmd SUBACK", 128), ("wildcard SUBACK", 128), ("foreign PUBACK (MQTT 5)", 135))])
    messages = []

    def add(topic, **fields):
        body = dict(seq=len(messages) + 1, historical=False, **fields)
        messages.append(dict(topic=audit.ROOT + topic, qos=1, retain=False, payload=body))

    for i in range(5, 120, 5):
        add("telemetry", run_id=7, cycle_id=i // 60 + 1, sec=i % 60, means=[1] * 6,
            uptime_ms=i * 1000, interval_ms=5000)
        if i % 10 == 0:
            add("status", firmware_version=version, online=True, queue_used=0, dropped=0,
                uptime_ms=i * 1000)
    add("cycle", run_id=7, cycle_id=1, complete=False, missing_seconds=[24], missing_count=1)
    add("cycle", run_id=7, cycle_id=2, complete=True, missing_seconds=[], missing_count=0,
        feature_version=1, features=[1, 0, 1, 1] * 6)
    save(dest / "messages.jsonl", messages)
    assert audit.verify(dest, tmp_path, replay)["features_checked"] == 24
    messages[-2]["payload"]["features"] = [0] * 24
    save(dest / "messages.jsonl", messages)
    with pytest.raises(ValueError, match="gap report"):
        audit.verify(dest, tmp_path, replay)
