import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from replay import verify_boost as audit
from replay.commands import boost
from replay.uart import encode


def reports(interval=1000):
    last = 0
    times = [5000, 10000, *range(14100, 44000, interval)]
    times.extend(range(times[-1] + 5000, times[-1] + 15001, 5000))
    for now in times:
        yield dict(uptime_ms=now, interval_ms=now - last, led_on=14000 <= now < 44000,
                   led_activations=2 + int(now >= 14000))
        last = now


def test_measure_device_time():
    result = audit.measure(list(reports()), 14000, 44000)
    assert result["median_ms"] == 1000
    assert result["boost_intervals_ms"] == [1000] * 29
    assert result["after_ms"] == [5000, 5000]
    assert result["led_activations"] == 1


@pytest.mark.parametrize("case", [
    "late", "early", "gap", "median", "short", "led_off", "stuck", "twice", "slow_tail",
])
def test_measure_rejects_bad_evidence(case):
    data = list(reports(1110 if case == "median" else 1000))
    end = {"late": 45001, "early": 42999}.get(case, 44000)
    if case == "gap":
        del data[10]
    if case == "short":
        data.pop()
    if case == "led_off":
        data[5]["led_on"] = False
    if case == "stuck":
        data[-1]["led_on"] = True
    if case == "twice":
        data[-1]["led_activations"] += 1
    if case == "slow_tail":
        data[-1]["uptime_ms"] += 1000
        data[-1]["interval_ms"] += 1000
    with pytest.raises(ValueError):
        audit.measure(data, 14000, end)


def test_verify_links_command_cycles_and_acks(tmp_path, monkeypatch):
    at = "2026-12-19T00:00:00Z"
    frame = encode(7, 1, 0, [1.] * 312)
    monkeypatch.setattr(audit, "verify_uart", lambda *args, **kw: ("test", {0: frame}))
    monkeypatch.setattr(audit, "verify_access", lambda dest: None)
    monkeypatch.setattr(audit, "checked_file", lambda *args: b"1" + b",1,0,1,1" * 6
                        + b"\n2" + b",1,0,1,1" * 6)
    command = dict(sent_at=at, topic=audit.ROOT + "cmd", source="manual_test",
                   qos=1, retain=False, payload=json.loads(boost(cycle_id=1)))
    (tmp_path / "command.json").write_text(json.dumps(command))
    messages = []

    def add(topic, **fields):
        if topic != "ack":
            fields.update(seq=len(messages), historical=False)
        messages.append(dict(topic=audit.ROOT + topic, received_at=at, payload=fields,
                             qos=1, retain=False))
        return fields

    def verify():
        (tmp_path / "messages.jsonl").write_text(
            "".join(json.dumps(m) + "\n" for m in messages))
        return audit.verify(tmp_path, tmp_path, tmp_path / "7")

    cycle = dict(run_id=7, complete=True, missing_count=0, missing_seconds=[],
                 feature_version=1, features=[1, 0, 1, 1] * 6)
    add("status", online=True, firmware_version="test", dropped=0, uptime_ms=0)
    for t in reports():
        if t["uptime_ms"] == 14100:
            first = add("cycle", cycle_id=1, uptime_ms=13500, **cycle)
            add("ack", run_id=7, cmd_id="c104", status="applied", interval_ms=1000, uptime_ms=14000)
            messages.append(messages[-1])  # Identical QoS 1 delivery
        if t["uptime_ms"] == 48100:
            restored = add("ack", run_id=7, cmd_id="c104", status="restored",
                           interval_ms=5000, uptime_ms=44000)
        add("telemetry", run_id=7, cycle_id=1, sec=0, means=[1.] * 6, **t)
    add("cycle", cycle_id=2, uptime_ms=73500, **cycle)
    assert verify()["duration_ms"] == 30000
    assert "restored" in (tmp_path / "boost_timeline.csv").read_text()
    for item, key, wrong in [(first, "historical", True), (first, "uptime_ms", 3999),
                             (restored, "cmd_id", "another"), (restored, "run_id", 8),
                             (restored, "interval_ms", 1000)]:
        original = item[key]
        item[key] = wrong
        with pytest.raises(ValueError):
            verify()
        item[key] = original


@pytest.mark.parametrize("case", ["valid", "incomplete", "offline", "no_restore"])
def test_capture_only_triggers_once_for_live_target(tmp_path, monkeypatch, case):
    from replay import mqtt

    dest = tmp_path / "capture"
    dest.mkdir()
    (tmp_path / "version.txt").write_text("test")
    observer = Mock()
    monkeypatch.setattr(mqtt, "connect", lambda *args: (observer, None))
    monkeypatch.setattr(mqtt, "subscribe", lambda *args: SimpleNamespace(value=1))
    send = Mock(return_value="test-id")
    monkeypatch.setattr(mqtt, "send_boost", send)

    def feed(client, done, seconds):
        def deliver(topic, **fields):
            payload = json.dumps(dict(uptime_ms=1234, **fields))
            msg = SimpleNamespace(topic=audit.ROOT + topic, payload=payload, qos=1, retain=False)
            client.on_message(client, None, msg)

        deliver("status", online=case != "offline", firmware_version="test", dropped=0)
        cycle = dict(cycle_id=1, complete=case != "incomplete", missing_count=0,
                     missing_seconds=[], features=[1] * 24)
        deliver("cycle", run_id=6, historical=False, **cycle)
        deliver("cycle", run_id=7, historical=True, **cycle)
        send.assert_not_called()
        for _ in range(2):
            deliver("cycle", run_id=7, historical=False, **cycle)
        deliver("ack", run_id=7, cmd_id="test-id", status="applied")
        deliver("ack", run_id=7, cmd_id="other" if case == "no_restore" else "test-id",
                status="restored")
        deliver("cycle", run_id=7, cycle_id=2, historical=False)
        assert done()

    monkeypatch.setattr(mqtt, "wait", feed)
    if case == "valid":
        mqtt.capture(dest, "observer", "controller", 7)
    else:
        with pytest.raises(ValueError, match="BOOST withheld|expected applied and restored"):
            mqtt.capture(dest, "observer", "controller", 7)
    assert send.call_count == (1 if case in ("valid", "no_restore") else 0)
