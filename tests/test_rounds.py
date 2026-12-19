import csv
import hashlib
import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from replay import mqtt_board, verify_rounds
from replay.commands import boost
from replay.provision import ROOT
from replay.rounds import RoundTest
from replay.uart import encode


def message(kind):
    return SimpleNamespace(topic=ROOT + kind, qos=1, retain=False, dup=False)


ONLINE = dict(historical=False, online=True, dropped=0, firmware_version="test")
COMPLETE = dict(run_id=9, cycle_id=1, historical=False, complete=True, missing_count=0,
                missing_seconds=[], feature_version=1, features=[1., 0., 1., 1.] * 6)


def test_uart_replay_covers_last_restoration(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = b"".join(encode(2, i // 60 + 1, i % 60, [1.] * 312) for i in range(1800))
    (tmp_path / "features.bin").write_bytes(source)
    (tmp_path / "fixtures.sha256").write_text(hashlib.sha256(source).hexdigest() + "  features.bin")
    (tmp_path / "version.txt").write_text("0123456789abcdef")
    vcp = Mock()
    vcp.read.return_value = bytes([1, 1, 192, 168, 1, 93])
    monkeypatch.setattr(mqtt_board, "open_vcp", lambda port: nullcontext(vcp))
    monkeypatch.setattr(mqtt_board, "exchange", lambda port, frame: b"ER0123456789abcdef" + frame)
    monkeypatch.setattr(mqtt_board, "time", Mock(monotonic=lambda: 0))
    mqtt_board.send(tmp_path, tmp_path, "test", 9, ten_rounds=True)
    replay = tmp_path / "artifacts/replays/9"
    _, frames = verify_rounds.verify_uart(tmp_path / "capture", tmp_path, replay, gap=False, cycles=11)
    assert len(frames) == 660
    assert frames[659] == encode(9, 11, 59, [1.] * 312)
    assert [c.args[0] for c in mqtt_board.time.sleep.call_args_list] == list(range(660))
    with pytest.raises(ValueError, match="does not match"):
        verify_rounds.verify_uart(tmp_path / "capture", tmp_path, replay, gap=False)


def test_manual_rounds_repeat_even_after_applied_and_stop_at_ten():
    sent = []
    test = RoundTest(9, "test", lambda payload, attempt: sent.append((payload, attempt)))
    for i in range(1, 12):
        now = i * 60000
        test.receive(now - 10, message("status"), ONLINE)
        for _ in range(2):
            test.receive(now, message("cycle"), dict(COMPLETE, cycle_id=i))
        if i == 11:
            break
        cmd_id = json.loads(sent[-1][0])["cmd_id"]
        payload = boost(run_id=9, cycle_id=i, cmd_id=cmd_id)
        applied = dict(run_id=9, cmd_id=cmd_id, status="applied",
                       uptime_ms=now + 100, interval_ms=1000)
        test.receive(now + 150, message("ack"), applied)
        test.tick(now + 1999)
        assert sent[-1] == (payload, 1)
        test.tick(now + 2000)
        assert sent[-1] == (payload, 2)
        test.receive(now + 2050, message("ack"), applied)
        test.tick(now + 4000)
        restored = dict(applied, status="restored", uptime_ms=now + 30100, interval_ms=5000)
        test.receive(now + 30150, message("ack"), restored)
    assert len(sent) == 20
    assert len({json.loads(payload)["cmd_id"] for payload, _ in sent}) == 10


def test_commands_require_fresh_complete_cycle_and_previous_restoration():
    publish = Mock()
    test = RoundTest(9, "test", publish)
    test.receive(0, message("status"), ONLINE)
    test.receive(10, message("cycle"), dict(COMPLETE, historical=True))
    test.receive(10, message("cycle"), dict(COMPLETE, run_id=8))
    for now, cycle in [(100, dict(COMPLETE, complete=False)), (16000, COMPLETE)]:
        with pytest.raises(ValueError, match="withheld"):
            test.receive(now, message("cycle"), cycle)
    publish.assert_not_called()
    test.receive(20000, message("status"), ONLINE)
    test.receive(20100, message("cycle"), COMPLETE)
    with pytest.raises(ValueError, match="withheld"):
        test.receive(20200, message("cycle"), dict(COMPLETE, cycle_id=2))
    publish.assert_called_once()


def stamp(ms):
    return (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(milliseconds=ms)).isoformat()


@pytest.fixture
def capture(tmp_path, monkeypatch):
    frame = encode(9, 1, 0, [1.] * 312)
    frames = dict.fromkeys(range(660), frame)
    monkeypatch.setattr(verify_rounds, "verify_uart", lambda *a, **kw: ("test", frames))
    monkeypatch.setattr(verify_rounds, "verify_access", lambda dest: None)
    monkeypatch.setattr(verify_rounds, "cycle_features",
                        lambda *a: dict.fromkeys(range(1, 12), COMPLETE["features"]))
    commands, messages = [], []

    def add(kind, ms, **body):
        if kind != "ack":
            body.update(seq=len(messages) + 1, historical=False)
        messages.append(dict(received_at=stamp(ms), topic=ROOT + kind, payload=body,
                             qos=1, retain=False, dup=False))

    last = 0
    for i in range(1, 12):
        end = i * 60000
        # Each boost starts 100 ms after a cycle boundary. The first 30
        # reports of the following cycle are at 1 Hz.
        for sec in range(1, 61):
            active = i > 1 and sec <= 30
            if not active and sec % 5:
                continue
            now = end - 60000 + 1000 * sec
            add("telemetry", now, run_id=9, cycle_id=i, sec=sec-1, uptime_ms=now,
                interval_ms=now-last, led_on=active, led_activations=i-1, means=[1.] * 6)
            last = now
        add("status", end, uptime_ms=end, **ONLINE)
        add("cycle", end, uptime_ms=end, **dict(COMPLETE, cycle_id=i))
        if i == 11:
            break
        cmd_id = f"test-{i}"
        for attempt, at in enumerate([end + 10, end + 2010], 1):
            commands.append(dict(source="manual_test", topic=ROOT + "cmd", qos=1, retain=False,
                                 payload=boost(run_id=9, cycle_id=i, cmd_id=cmd_id),
                                 sent_at=stamp(at), received_at=stamp(at+1), attempt=attempt,
                                 puback_mid=len(commands)+1))
            add("ack", at+100, cmd_id=cmd_id, run_id=9, status="applied",
                interval_ms=1000, uptime_ms=end+100)
        add("ack", end+30110, cmd_id=cmd_id, run_id=9, status="restored",
            interval_ms=5000, uptime_ms=end+30100)
    messages.sort(key=lambda row: datetime.fromisoformat(row["received_at"]))

    def verify():
        for name, records in [("commands", commands), ("messages", messages)]:
            (tmp_path / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
        return verify_rounds.verify(tmp_path, tmp_path, tmp_path / "9")

    return commands, messages, verify


def test_offline_rounds_keep_both_applied_receipts(capture, tmp_path):
    _, messages, verify = capture
    ack = next(r for r in messages if r["topic"] == ROOT + "ack")
    messages.insert(messages.index(ack) + 1, dict(ack, dup=True))
    result = verify()
    assert len(result["rounds"]) == 10 and result["frames"] == 660
    assert all(m["median_ms"] == 1000 and m["duration_ms"] == 30000 for m in result["rounds"])
    with (tmp_path / "rounds.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10
    assert rows[-1]["cmd_id"] == "test-10"
    assert rows[-1]["applied_rx"] != rows[-1]["replay_rx"]


@pytest.mark.parametrize("case", [
    "missing_retry", "changed_payload", "same_id", "wrong_run", "broker_dup",
    "before_retry", "reapplied", "delayed_restore", "double_led", "missing_tail",
    "reused_puback", "wrong_ack", "missing_status",
])
def test_one_bad_round_fails_the_entire_batch(capture, case):
    commands, messages, verify = capture
    acks = [r for r in messages if r["topic"] == ROOT + "ack"]
    if case == "missing_retry":
        commands.pop()
    elif case == "changed_payload":
        commands[7]["payload"] = commands[7]["payload"].replace("1000", "2000")
    elif case == "same_id":
        commands[2]["payload"] = commands[0]["payload"]
    elif case == "wrong_run":
        acks[7]["payload"]["run_id"] = 8
    elif case == "broker_dup":
        acks[7]["dup"] = True
    elif case == "before_retry":
        acks[7]["received_at"] = acks[6]["received_at"]
    elif case == "reapplied":
        acks[7]["payload"]["uptime_ms"] += 2000
    elif case == "delayed_restore":
        acks[8]["payload"]["uptime_ms"] += 2000
    elif case == "double_led":
        next(r["payload"] for r in messages if r["payload"].get("led_on"))["led_activations"] += 1
    elif case == "missing_tail":
        messages.pop()
    elif case == "reused_puback":
        commands[7]["puback_mid"] = commands[6]["puback_mid"]
    elif case == "wrong_ack":
        acks[11]["payload"]["cmd_id"] = "other"
    elif case == "missing_status":
        messages[:] = [r for r in messages if r["topic"] != ROOT + "status"]
    with pytest.raises(ValueError):
        verify()
