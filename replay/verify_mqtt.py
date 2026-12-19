"""Offline checks for the recorded UART and MQTT messages in a physical P2-05 run."""

import csv
import ipaddress
import json
import math
import sys
from datetime import datetime
from itertools import islice
from pathlib import Path

from .h1 import checked_file
from .metrics import live_frames
from .provision import ROOT
from .s2 import TOLERANCE
from .uart import CHANNELS, HEADER, PAYLOAD


def check_values(actual, expected):
    for i, (value, ref) in enumerate(zip(actual, expected, strict=True)):
        if not math.isfinite(value) or abs(value - ref) > TOLERANCE * max(1, abs(ref)):
            raise ValueError(f"value {i}: {value} != {ref}")


def means(frame):
    values = iter(PAYLOAD.unpack_from(frame, HEADER.size))
    return [sum(islice(values, count)) / count for count in CHANNELS.values()]


def rows(path):
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if datetime.fromisoformat(row["received_at"]).tzinfo is None:
            raise ValueError("missing timestamp zone")
        yield row


def verify_uart(dest, s2, replay, *, gap, cycles=2):
    run = int(replay.name)
    version = (dest.parent / "version.txt").read_text().strip()
    source = checked_file(s2, "features.bin", "fixtures.sha256")
    frames = dict(enumerate(islice(live_frames(source, run), cycles * 60)))
    if len(frames) != cycles * 60:
        raise ValueError("not enough source frames for the MQTT replay")
    if gap:
        del frames[24]
    receipts = list(rows(replay / "uart.jsonl"))
    if [r["index"] for r in receipts] != list(frames) or any(
            r["version"] != version or r["run_id"] != run or r["carrier"] != 1 or r["mqtt"] != 1
            for r in receipts):
        raise ValueError("UART replay does not match test plan")

    with (replay / "received.bin").open("rb") as raw:
        for row in receipts:
            expected = (b"ER" + version.encode() + frames[row["index"]] + bytes([1, 1])
                        + ipaddress.IPv4Address(row["ip"]).packed)
            if raw.read(len(expected)) != expected:
                raise ValueError("invalid UART receipt")
        if raw.read(1):
            raise ValueError("trailing UART bytes")

    return version, frames


def verify_access(dest):
    access = {r["action"]: r["code"] for r in rows(dest / "access.jsonl")}
    if access != {"anonymous": 135, "own cmd SUBACK": 1, "foreign cmd SUBACK": 128,
                  "wildcard SUBACK": 128, "foreign PUBACK (MQTT 5)": 135}:
        raise ValueError("missing access-control evidence")


def verify(dest, s2, replay):
    run = int(replay.name)
    version, frames = verify_uart(dest, s2, replay, gap=True)
    verify_access(dest)
    reference = checked_file(s2, "features_reference.csv", "features.sha256")
    features = next(row[1:] for row in csv.reader(reference.decode().splitlines()) if row[0] == "2")
    cycles = {}
    telemetry, statuses = [], []
    seen = {}
    for row in rows(dest / "messages.jsonl"):
        body = row["payload"]
        if body.get("historical") or body.get("run_id", run) != run:
            continue
        topic = row["topic"]
        if row["qos"] != 1 or row["retain"] or topic not in (
                ROOT + "telemetry", ROOT + "cycle", ROOT + "status"):
            raise ValueError("unexpected topic, QoS or retain")
        key = body["seq"]
        if key in seen:
            if seen[key] != (topic, body):
                raise ValueError("conflicting sequence")
            continue
        seen[key] = (topic, body)
        if topic == ROOT + "status":
            if (body["online"] is not True or body["firmware_version"] != version
                    or not 0 <= body["queue_used"] <= 64 or body["dropped"] != 0):
                raise ValueError("invalid board status")
            statuses.append(body["uptime_ms"])
        elif topic == ROOT + "telemetry":
            index = (body["cycle_id"] - 1) * 60 + body["sec"]
            if not 0 <= body["sec"] < 60 or not 4900 <= body["interval_ms"] <= 5200:
                raise ValueError("invalid telemetry interval or second")
            check_values(body["means"], means(frames[index]))
            if telemetry and body["uptime_ms"] - telemetry[-1] != body["interval_ms"]:
                raise ValueError("telemetry gap")
            telemetry.append(body["uptime_ms"])
        else:
            cycle = body["cycle_id"]
            if cycle in cycles:
                raise ValueError("duplicate cycle result")
            cycles[cycle] = body

    if len(telemetry) < 23 or len(statuses) < 11 or any(
            not 9900 <= b - a <= 10200 for a, b in zip(statuses, statuses[1:])):
        raise ValueError("missing periodic reports")
    if set(cycles) != {1, 2}:
        raise ValueError("expected two cycles")
    gap, full = cycles[1], cycles[2]
    if (gap["complete"] is not False or gap["missing_seconds"] != [24]
            or gap["missing_count"] != 1 or "features" in gap or "feature_version" in gap):
        raise ValueError("invalid gap report")
    if (full["complete"] is not True or full["missing_seconds"] or full["missing_count"]
            or full["feature_version"] != 1):
        raise ValueError("invalid complete report")
    check_values(full["features"], list(map(float, features)))
    return dict(run_id=run, version=version, frames=len(frames), telemetry=len(telemetry),
                status=len(statuses), missing_seconds=[24], features_checked=len(features))


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2))
