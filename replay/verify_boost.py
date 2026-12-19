"""Reconstruct a single physical P2-08 test from UART receipts and MQTT traffic."""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

from .commands import boost
from .h1 import checked_file, table
from .provision import ROOT
from .verify_mqtt import check_values, means, rows, verify_access, verify_uart


def measure(telemetry, start, end):
    """Use only differences between device timestamps, never broker arrival times."""
    if not 29000 <= end - start <= 31000:
        raise ValueError("restoration outside 29–31 s")
    for prev, cur in zip(telemetry, telemetry[1:]):
        delta = cur["uptime_ms"] - prev["uptime_ms"]
        if delta <= 0 or delta != cur["interval_ms"]:
            raise ValueError("telemetry gap or inconsistent interval")

    before = [t for t in telemetry if t["uptime_ms"] < start]
    active = [t for t in telemetry if start <= t["uptime_ms"] < end]
    after = [t for t in telemetry if t["uptime_ms"] >= end]
    # The first active interval can straddle application. Require coverage of
    # the boost and two whole intervals entirely after restoration.
    if (len(before) < 2 or len(active) < 26 or len(after) < 3
            or active[0]["uptime_ms"] - start > 1300 or end - active[-1]["uptime_ms"] > 1300):
        raise ValueError("insufficient telemetry coverage")
    if any(not 4900 <= t["interval_ms"] <= 5200 for t in before + after):
        raise ValueError("expected 5 s cadence before and after BOOST")
    intervals = [t["interval_ms"] for t in active[1:]]
    if not 900 <= median(intervals) <= 1100:
        raise ValueError("BOOST median outside 0.9–1.1 s")
    baseline = before[0]["led_activations"]
    for group, on, count in [(before, False, baseline), (active, True, baseline + 1),
                             (after, False, baseline + 1)]:
        if any(t["led_on"] is not on or t["led_activations"] != count for t in group):
            raise ValueError("LED must switch on once and switch off at restoration")
    return dict(applied_ms=start, restored_ms=end, duration_ms=end - start,
                before_ms=[t["interval_ms"] for t in before], boost_intervals_ms=intervals,
                median_ms=median(intervals), after_ms=[t["interval_ms"] for t in after[1:]],
                led_activations=after[-1]["led_activations"] - baseline)


def cycle_features(s2, count):
    reference = checked_file(s2, "features_reference.csv", "features.sha256")
    features = {int(r[0]): list(map(float, r[1:])) for r in csv.reader(reference.decode().splitlines())
                if r[0].isdigit() and 1 <= int(r[0]) <= count}
    if len(features) != count or any(len(values) != 24 for values in features.values()):
        raise ValueError("incomplete feature reference")
    return features


def reports(dest, run, version, frames, features):
    """Check common P2-08/10 evidence. Preserve ACK deliveries for retry attribution."""
    seen = {}
    online = False
    for row in rows(dest / "messages.jsonl"):
        body = row["payload"]
        if body.get("run_id", run) != run or body.get("historical"):
            continue
        kind = row["topic"].removeprefix(ROOT)
        if (not row["topic"].startswith(ROOT) or row["qos"] != 1 or row["retain"]
                or kind not in ("ack", "status", "cycle", "telemetry")
                or (kind != "ack" and body.get("historical") is not False)
                or (kind != "status" and body.get("run_id") != run)):
            raise ValueError("invalid topic, QoS or retain")
        if kind != "ack":
            key = body["seq"]
            if key in seen:
                if seen[key] != (kind, body):
                    raise ValueError("conflicting sequence")
                continue
            seen[key] = (kind, body)
        if kind == "status":
            if (body["firmware_version"] != version or body["online"] is not True
                    or body["dropped"]):
                raise ValueError("invalid board status")
            online = True
        elif kind == "cycle":
            cycle = body["cycle_id"]
            if (not online or cycle not in features
                    or body["complete"] is not True or body["missing_count"] or body["missing_seconds"]
                    or body["feature_version"] != 1):
                raise ValueError("invalid source cycle")
            check_values(body["features"], features[cycle])
        elif kind == "telemetry":
            index = (body["cycle_id"] - 1) * 60 + body["sec"]
            if not 0 <= body["sec"] < 60 or index not in frames:
                raise ValueError("unexpected telemetry frame")
            check_values(body["means"], means(frames[index]))
        yield kind, row


def verify(dest, s2, replay):
    run = int(replay.name)
    version, frames = verify_uart(dest, s2, replay, gap=False)
    verify_access(dest)
    features = cycle_features(s2, 2)
    sent = json.loads((dest / "command.json").read_text())
    sent_at = datetime.fromisoformat(sent["sent_at"])
    cmd_id = sent["payload"]["cmd_id"]
    if (not 3 <= run <= 0xffffffff or not cmd_id or sent_at.tzinfo is None
            or sent["source"] != "manual_test"
            or sent["topic"] != ROOT + "cmd" or sent["qos"] != 1 or sent["retain"]
            or sent["payload"] != json.loads(boost(cmd_id=cmd_id, run_id=run, cycle_id=1))):
        raise ValueError("invalid test command")

    events, telemetry = [], []
    cycles, acks, seen = {}, {}, {}
    for kind, row in reports(dest, run, version, frames, features):
        body = row["payload"]
        if kind == "cycle":
            cycle = body["cycle_id"]
            if cycle in cycles or (cycle == 1 and datetime.fromisoformat(row["received_at"]) > sent_at):
                raise ValueError("invalid source cycle")
            cycles[cycle] = body["uptime_ms"]
        elif kind == "ack":
            status = body["status"]
            if (body["cmd_id"] != cmd_id or status not in ("applied", "restored")
                    or body["interval_ms"] != (1000 if status == "applied" else 5000)
                    or datetime.fromisoformat(row["received_at"]) < sent_at):
                raise ValueError("unexpected ACK")
            if status in seen:
                if seen[status] != body:
                    raise ValueError("conflicting ACK")
                continue
            seen[status] = body
            acks[status] = body["uptime_ms"]
        elif kind == "telemetry":
            telemetry.append(body)
        events.append(dict(host_utc=row["received_at"], event=body.get("status", kind),
                           **{k: body.get(k) for k in ("uptime_ms", "seq", "cycle_id", "sec",
                                                       "cmd_id", "interval_ms", "led_on",
                                                       "led_activations")}))
    if (list(cycles) != [1, 2] or list(acks) != ["applied", "restored"]
            or not 0 <= acks["applied"] - cycles[1] <= 10000 or acks["restored"] >= cycles[2]):
        raise ValueError("missing cycles, missing ACK or invalid command window")
    # The command has a host send time only. Do not invent a board timestamp.
    events.append(dict(host_utc=sent["sent_at"], event="cmd", cycle_id=1,
                       cmd_id=cmd_id, interval_ms=sent["payload"]["interval_ms"]))
    events.sort(key=lambda event: datetime.fromisoformat(event["host_utc"]))
    result = dict(run_id=run, version=version, cmd_id=cmd_id, frames=len(frames),
                  cycle_end_ms=cycles[1], telemetry=len(telemetry),
                  **measure(telemetry, acks["applied"], acks["restored"]))
    table(dest, "boost_timeline.csv", events)
    (dest / "boost_summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2))
