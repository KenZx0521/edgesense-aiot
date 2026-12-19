import csv
import json
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from replay.commands import boost
from replay.provision import ROOT
from replay.tracking import BoostTracker
from replay.verify_tracking import verify


def reply(**changes):
    body = dict(cmd_id="c104", run_id=7, status="applied", interval_ms=1000, uptime_ms=63200)
    return json.dumps(body | changes).encode()


@pytest.fixture
def command():
    publish = Mock(side_effect=[SimpleNamespace(rc=0, mid=42), SimpleNamespace(rc=0, mid=43)])
    tracker = BoostTracker(7, 412, cmd_id="c104")
    tracker.poll(10000, publish)
    return tracker, publish


@pytest.mark.parametrize("puback", [False, True])
def test_exact_deadlines_with_or_without_broker_receipts(command, puback):
    tracker, publish = command
    for now, mid in [(10000, 42), (12000, 43)]:
        tracker.puback(now + 10, 999)
        if puback:
            tracker.puback(now + 20, mid)
            tracker.puback(now + 500, mid)
        tracker.poll(now + 1999, publish)
        assert tracker.deadline_ms == now + 2000
        assert tracker.status == "pending"
        tracker.poll(now + 2000, publish)
    assert tracker.status == "unconfirmed"
    tracker.poll(100000, publish)
    assert tracker.retries == 1
    assert publish.call_args_list == [call(ROOT + "cmd", boost(), qos=1, retain=False)] * 2
    assert tracker.pubacks == ({42, 43} if puback else set())
    assert [e["host_ms"] for e in tracker.events if e["event"] != "puback"] == [
        10000, 12000, 14000]


@pytest.mark.parametrize("status,interval", [("applied", 1000), ("rejected", 5000)])
def test_device_response_stops_retries_without_puback(command, status, interval):
    tracker, publish = command
    tracker.ack(11999, ROOT + "ack", reply(status=status, interval_ms=interval), qos=1, retain=False)
    tracker.poll(12000, publish)
    tracker.poll(20000, publish)
    assert tracker.status == status and tracker.retries == 0
    publish.assert_called_once()


def test_reply_before_retry_puback_and_duplicate_after_restore(command):
    tracker, publish = command
    tracker.puback(10010, 42)
    tracker.poll(12000, publish)
    tracker.ack(12030, ROOT + "ack", reply(), qos=1, retain=False)
    tracker.puback(12031, 43)
    tracker.poll(14000, publish)
    tracker.ack(40030, ROOT + "ack", reply(status="restored", interval_ms=5000, uptime_ms=93200),
                qos=1, retain=False)
    tracker.ack(40040, ROOT + "ack", reply(), qos=1, retain=False)
    assert tracker.status == "applied" and tracker.retries == 1
    assert list(tracker.acks) == ["applied", "restored"]
    assert [e["event"] for e in tracker.events] == [
        "send", "puback", "retry", "ack", "puback", "ack"]
    with pytest.raises(ValueError, match="conflicting"):
        tracker.ack(40050, ROOT + "ack", reply(uptime_ms=65200), qos=1, retain=False)
    assert tracker.acks["applied"]["uptime_ms"] == 63200


@pytest.mark.parametrize("delay", [2000, 2500])
def test_late_reply_before_timer_poll_preserves_timeout(command, delay):
    tracker, publish = command
    tracker.poll(12025, publish)
    tracker.ack(12025 + delay, ROOT + "ack", reply(), qos=1, retain=False)
    tracker.ack(15000, ROOT + "ack", reply(), qos=1, retain=False)
    tracker.poll(50000, publish)
    assert tracker.status == "unconfirmed"
    assert tracker.events[-2] == dict(event="timeout", host_ms=14025, status="unconfirmed")
    assert tracker.events[-1]["late"] and tracker.events[-1]["host_ms"] == 12025 + delay
    assert tracker.acks["applied"]["uptime_ms"] == 63200
    assert publish.call_count == 2


def test_unrelated_or_invalid_ack_cannot_confirm(command):
    tracker, publish = command
    for topic, qos, retain in [("edgesense/v1/other/ack", 1, False), (ROOT + "cmd", 1, False),
                               (ROOT + "ack", 0, False), (ROOT + "ack", 1, True)]:
        tracker.ack(10100, topic, reply(), qos=qos, retain=retain)
    for payload in [b"bad", b"[]", b"{}", reply(cmd_id="other"), reply(run_id=8),
                    reply(run_id=7.0), reply(uptime_ms=-1), reply(uptime_ms=True),
                    reply(interval_ms=5000), reply(status="puback")]:
        tracker.ack(10110, ROOT + "ack", payload, qos=1, retain=False)
    assert not tracker.acks
    tracker.poll(12000, publish)
    assert tracker.status == "pending" and tracker.retries == 1


def test_restored_without_applied_is_only_evidence_of_restoration(command):
    tracker, publish = command
    tracker.poll(12000, publish)
    tracker.ack(40000, ROOT + "ack", reply(status="restored", interval_ms=5000, uptime_ms=93200),
                qos=1, retain=False)
    assert tracker.status == "unconfirmed"
    assert list(tracker.acks) == ["restored"]


def test_tracking_evidence_separates_host_and_device_outcomes(tmp_path):
    expired = dict(case="expired", uptime_ms=70001, actual="reject",
                   ack=reply(status="rejected", interval_ms=5000, uptime_ms=70001).decode())
    first = dict(uptime_ms=63200, actual="apply", ack=reply().decode())
    retry = dict(first, uptime_ms=65200, actual="replay")
    verify(tmp_path, [expired], [first, retry])
    with (tmp_path / "command_tracking.csv").open() as f:
        rows = {r["case"]: r for r in csv.DictReader(f)}
    assert rows["puback_only"]["device_applications"] == "0"
    assert rows["both_lost"]["device_applications"] == "1"
    assert rows["first_lost"]["final_status"] == "applied"
    assert rows["late"]["final_status"] == "unconfirmed"
    assert rows["late"]["ack_status"] == "applied"
    log = (tmp_path / "command_tracking.jsonl").read_text().splitlines()
    events = [json.loads(line) for line in log]
    assert [e["host_ms"] for e in events if e.get("late")] == [4500]
    with pytest.raises(ValueError, match="command tracking mismatch"):
        verify(tmp_path, [expired], [first, dict(retry, actual="apply")])
