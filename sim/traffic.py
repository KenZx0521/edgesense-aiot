"""P4-10. Isolated PC-device MQTT experiment. Only the dynamic arm sends commands."""
import argparse
import json
import os
import platform
import secrets
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from queue import Queue
from threading import Event, Lock

import numpy as np
import paho.mqtt.client as mqtt

from backend.decisions import Window, boost_rejection
from backend.policy import Situation
from backend.store import SCHEMAS
from models.baseline import write_csv
from models.holdout import board_features, compare, samples
from models.split import ARCHIVE, digest
from replay.commands import boost
from replay.features import reference
from replay.uart import CHANNELS, SECONDS
from replay.verify_features import read_results
from .load import wait_until

OUT = Path("/evidence")
ROOT = "edgesense/v1/sim-c2/"
MODES = ("fixed5", "fixed1", "dynamic")
MARKS = (2, 5, 8)
KINDS = ("telemetry", "cycle", "status", "cmd", "ack")
SECOND = 1_000_000_000


def values(xs):
    return [float(format(x, ".9g")) for x in xs]


def prepare(p2, board, out):
    """C1. Read actual firmware outputs and recompute all ten reference vectors."""
    console = p2 / "console.log"
    qemu = read_results(console.read_text())
    firmware = np.asarray([qemu[i] for i in range(1, 11)], dtype=np.float32)
    source = dict(qemu=digest(console), archive=digest(ARCHIVE))
    if board:
        firmware = board_features(board / "features_diff.csv")[:10].astype(np.float32)
        source["board"] = digest(board / "features_diff.csv")
        resources = json.loads((board / "resources.json").read_text())
        source.update(memory=resources["memory"], firmware_version=resources["version"])
    rows, means = [], {}
    for cycle, raw in samples(10):
        actual = firmware[cycle-1]
        checks = compare(np.array([reference(raw)]), actual[None, :])
        size = sum(x.nbytes for x in raw.values())
        if checks["failed"] or (size, actual.nbytes) != (74880, 96):
            raise ValueError(f"cycle {cycle}: data size or feature mismatch")
        rows.append(dict(cycle_id=cycle, raw_bytes=size, feature_bytes=actual.nbytes,
                         ratio=size/actual.nbytes, max_abs_error=checks["worst"]["error"],
                         field=checks["worst"]["field"], passed=True))
        means[cycle] = np.stack([raw[c].reshape(SECONDS, rate).mean(axis=1, dtype=np.float64)
                                 for c, rate in CHANNELS.items()], axis=1).astype(np.float32)
    write_csv(out / "C_sizes.csv", rows)
    return firmware, means, source


def connect(stack, user, kind=None, callback=None):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="c2-" + user)
    client.username_pw_set(user, os.environ["C_SECRET"] + "-" + user)
    ready = Event()

    def connected(c, userdata, flags, reason, properties):
        if not reason.is_failure:
            if kind:
                c.subscribe(ROOT + kind, 1)
            else:
                ready.set()

    def subscribed(c, userdata, mid, reasons, properties):
        if [r.value for r in reasons] == [1]:
            ready.set()

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_message = callback
    client.connect("mq", 1883)
    client.loop_start()
    stack.callback(client.loop_stop)
    stack.callback(client.disconnect)
    if not ready.wait(5):
        raise RuntimeError(f"{user} did not become ready")
    return client


def analyze(mode, trial, run, sent, received, marks, unit, elapsed):
    """Count all received payload bytes. Match exact bodies, deduplicate event telemetry by seq."""
    if tuple(marks) != MARKS:
        raise ValueError("missing event marks")
    planned = {(kind, raw) for kind, raw, _ in sent}
    if len(planned) != len(sent):
        raise ValueError("duplicate planned message")
    sizes, counts, seen, fresh = Counter(), Counter(), set(), {}
    for kind, raw, stamp in received:
        if (kind, raw) not in planned:
            raise ValueError("unexpected MQTT payload")
        sizes[kind] += len(raw)
        counts[kind] += 1
        seen.add((kind, raw))
        if kind == "telemetry":
            data = json.loads(raw)
            if data["run_id"] == run and not data["historical"]:
                fresh.setdefault(data["seq"], (data["cycle_id"], stamp))
    summary = dict(mode=mode, trial=trial, run_id=run, elapsed_s=elapsed,
                   sent=len(sent), received=len(received), lost=len(planned-seen),
                   duplicates=len(received)-len(seen), total_bytes=sum(sizes.values()))
    for kind in KINDS:
        summary[kind + "_bytes"] = sizes[kind]
        summary[kind + "_count"] = counts[kind]
    for cycle, mark in marks.items():
        # Exclude an in-flight frame from the marked cycle, even if delivered after the marker.
        waits = [ts - mark for c, ts in fresh.values() if c > cycle and ts > mark]
        summary[f"wait_{cycle}_ms"] = min(waits)/1e6 if waits else None
        summary[f"unique_{cycle}"] = sum(t <= 30 * unit for t in waits)
    return summary


def adoption(rows):
    if Counter((r["mode"], r["trial"]) for r in rows) != Counter(
            (mode, n) for mode in MODES for n in (1, 2, 3)):
        raise ValueError("need three complete trials per mode")
    totals = {}
    for mode in MODES:
        group = [r for r in rows if r["mode"] == mode]
        totals[mode] = dict(payload_bytes=sum(r["total_bytes"] for r in group),
                            unique_30s=sum(r[f"unique_{i}"] for i in MARKS for r in group))
    dynamic = totals["dynamic"]
    use = (dynamic["payload_bytes"] < totals["fixed1"]["payload_bytes"] and
           dynamic["unique_30s"] > totals["fixed5"]["unique_30s"])
    return dict(totals=totals, selected="dynamic" if use else "fixed5")


def trial(mode, number, run, unit, firmware, means, out):
    received, sent, marks, inbox = [], [], {}, Queue()
    pending = []
    seq = activations = 0
    deadline = None
    log = out / f"{number}-{mode}.jsonl"
    with ExitStack() as stack:
        file = stack.enter_context(log.open("x", buffering=1))

        log_lock = Lock()

        def log_event(*fields):
            with log_lock:
                print(json.dumps(fields), file=file)

        def record(direction, kind, payload, stamp):
            log_event(direction, stamp, kind, payload.decode())

        def receive(client, userdata, msg):
            stamp = time.monotonic_ns()
            kind = msg.topic.removeprefix(ROOT)
            received.append((kind, msg.payload, stamp))
            record("rx", kind, msg.payload, stamp)

        def command(client, userdata, msg):
            inbox.put((time.monotonic_ns(), json.loads(msg.payload), msg.qos, msg.retain))

        connect(stack, "observer", "+", receive)
        device = connect(stack, "simulator", "cmd", command)
        controller = connect(stack, "controller") if mode == "dynamic" else None

        def send(kind, body):
            nonlocal seq
            if kind in ("telemetry", "cycle", "status"):
                seq += 1
                body.update(seq=seq, historical=False)
            SCHEMAS[kind].model_validate(body)
            payload = json.dumps(body, separators=(",", ":"), allow_nan=False).encode()
            publisher = controller if kind == "cmd" else device
            stamp = time.monotonic_ns()
            info = publisher.publish(ROOT + kind, payload, qos=1, retain=False)
            if info.rc:
                raise RuntimeError(f"publish failed: {info.rc}")
            pending.append(info)
            sent.append((kind, payload, stamp))
            record("tx", kind, payload, stamp)

        def ack(status, stamp):
            send("ack", dict(cmd_id=cmd["cmd_id"], run_id=run, status=status,
                             interval_ms=1000 if status == "applied" else 5000,
                             uptime_ms=(stamp-start)*1000//unit))

        start = time.monotonic_ns()
        log_event("start", start, run, mode)
        for tick in range(1, 601):
            target = start + tick*unit
            if deadline is not None and deadline <= target:
                wait_until(deadline)
                ack("restored", time.monotonic_ns())
                deadline = None
            wait_until(target)
            cycle, sec = divmod(tick-1, SECONDS)
            cycle += 1
            ms = tick*1000
            interval = 1 if mode == "fixed1" or deadline is not None else 5
            if tick % interval == 0:
                send("telemetry", dict(run_id=run, cycle_id=cycle, sec=sec, uptime_ms=ms,
                                       interval_ms=interval*1000, led_on=deadline is not None,
                                       led_activations=activations, means=values(means[cycle][sec])))
            if tick % 10 == 0:
                send("status", dict(online=True, firmware_version="c2-sim-v1", uptime_ms=ms,
                                    queue_used=0, dropped=0))
            if sec == SECONDS-1:
                send("cycle", dict(run_id=run, cycle_id=cycle, uptime_ms=ms, complete=True,
                                   missing_count=0, missing_seconds=[], feature_version=1,
                                   features=values(firmware[cycle-1])))
                if cycle in MARKS:
                    marks[cycle] = time.monotonic_ns()
                    log_event("mark", marks[cycle], cycle)
                    if mode == "dynamic":
                        # Scripted test event. Wait for the device's own MQTT delivery before applying.
                        expected = json.loads(boost(run_id=run, cycle_id=cycle,
                                                    cmd_id=f"c2-{run}-{cycle}"))
                        send("cmd", expected)
                        arrival, cmd, qos, retain = inbox.get(timeout=2)
                        window = Window(run, cycle, (arrival-marks[cycle])*1000//unit)
                        if (qos != 1 or retain or cmd != expected or
                                boost_rejection(Situation(1, 1), window, cmd)):
                            raise ValueError("invalid C2 command")
                        deadline = arrival + 30*unit
                        activations += 1
                        ack("applied", arrival)
                print(f"{mode} round {number}, cycle {cycle}, rx={len(received)}", flush=True)
            if tick % 10 == 0:
                for info in pending:
                    info.wait_for_publish(2)
                    if not info.is_published():
                        raise RuntimeError("missing PUBACK")
                pending.clear()
        end = time.monotonic_ns()
        log_event("end", end)
        elapsed = (end-start)/1e9
        until = time.monotonic()+2
        while len(received) < len(sent) and time.monotonic() < until:
            time.sleep(.01)
        if not inbox.empty() or activations != (3 if mode == "dynamic" else 0):
            raise RuntimeError("unexpected command count")
    return analyze(mode, number, run, sent, received, marks, unit, elapsed)


def run(p2, board, smoke):
    firmware, means, source = prepare(p2, board, OUT)
    unit = SECOND//100 if smoke else SECOND
    source.update(version="traffic-v1", smoke=smoke, ns_per_tick=unit, events=MARKS,
                  python=platform.python_version(), simulator=digest(Path(__file__)),
                  compose=digest(Path("infra/compose.traffic.yaml")))
    (OUT / "run.json").write_text(json.dumps(source, indent=2) + "\n")
    rows = []
    first_run = 100000000 + secrets.randbelow(800000000)
    for n in range(1, 2 if smoke else 4):
        for mode in MODES:
            row = trial(mode, n, first_run+len(rows), unit, firmware, means, OUT)
            rows.append(row)
            write_csv(OUT / "C_traffic.csv", rows)
            print(row, flush=True)
    if not smoke:
        summary = adoption(rows)
        (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("p2", type=Path)
    parser.add_argument("--board", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    run(args.p2, args.board, args.smoke)
