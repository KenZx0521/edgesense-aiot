"""P2-09. Replay independent network faults over checked QEMU command exchanges."""

import json
from types import SimpleNamespace

from .commands import boost
from .h1 import table
from .provision import ROOT
from .tracking import BoostTracker


def simulate(case, device, arrivals, expected, retries, applications):
    # Each case replays the same isolated fixture. Simulate only the network
    # and host clock, taking decisions and ACK bytes from the firmware.
    tracker = BoostTracker(7, 412, cmd_id="c104")
    sent = []

    def publish(topic, payload, *, qos, retain):
        if (topic, payload, qos, retain) != (ROOT + "cmd", boost(), 1, False):
            raise ValueError(f"altered publication in {case}")
        sent.append(now)
        return SimpleNamespace(rc=0, mid=len(sent))

    for now in sorted({0, 10, 1999, 2000, 2010, 3999, 4000, 6000, 60000, *arrivals}):
        tracker.poll(now, publish)
        if now in (10, 2010) and sent[-1] == now - 10:
            tracker.puback(now, len(sent))
        if now in arrivals:
            reply = device[arrivals[now]]["ack"]
            tracker.ack(now, ROOT + "ack", reply, qos=1, retain=False)

    acks = [e for e in tracker.events if e["event"] == "ack"]
    timeouts = [e["host_ms"] for e in tracker.events if e["event"] == "timeout"]
    applied = sum(r["actual"] == "apply" for r in device)
    # QoS 1 copies of the same reply contribute only the first receipt.
    expected_ack = [min(arrivals)] if arrivals else []
    late = [e["host_ms"] for e in acks if e["late"]]
    passed = (sent == [0, 2000][:1 + retries] and tracker.retries == retries
              and len(tracker.pubacks) == len(sent) and tracker.status == expected
              and timeouts == ([4000] if expected == "unconfirmed" else [])
              and [e["host_ms"] for e in acks] == expected_ack
              and late == [ms for ms in expected_ack if ms >= 4000]
              and (not device or sent == [r["uptime_ms"] - device[0]["uptime_ms"] for r in device])
              and applied == applications)
    row = dict(case=case, cmd_id=tracker.cmd_id, run_id=tracker.run_id, cycle_id=tracker.cycle_id,
               pubacks=len(tracker.pubacks), retries=tracker.retries, expected=expected,
               final_status=tracker.status, timeout_ms=timeouts[0] if timeouts else None,
               ack_status=next(iter(tracker.acks), None), ack_ms=acks[0]["host_ms"] if acks else None,
               late=bool(late), device_applications=applied, passed=passed)
    return row, tracker.events


def verify(out, policy, timeline):
    first, retry = timeline[:2]
    expired = next(r for r in policy if r["case"] == "expired")
    # Map host reception times to the zero-based publication that elicited
    # each ACK. In the late case both copies arrive after the final deadline.
    cases = [
        ("normal", [first], {50: 0}, "applied", 0, 1),
        ("rejected", [expired], {50: 0}, "rejected", 0, 0),
        ("puback_only", [], {}, "unconfirmed", 1, 0),
        ("first_lost", [first, retry], {2050: 1}, "applied", 1, 1),
        ("both_lost", [first, retry], {}, "unconfirmed", 1, 1),
        ("late", [first, retry], {4500: 0, 4800: 1}, "unconfirmed", 1, 1),
    ]
    rows = []
    with (out / "command_tracking.jsonl").open("w") as log:
        for case in cases:
            row, events = simulate(*case)
            rows.append(row)
            for event in events:
                print(json.dumps(dict(case=row["case"], cmd_id=row["cmd_id"], **event)), file=log)
    table(out, "command_tracking.csv", rows)
    failed = [r["case"] for r in rows if not r["passed"]]
    if failed:
        raise ValueError(f"command tracking mismatch: {failed}")
    print(f"P2-09 PASS: {len(rows)} cases, one retry at 2000 ms, timeout at 4000 ms, "
          "late ACK at 4500 ms.")
