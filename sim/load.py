"""S4: four independent, wall-clock MQTT trials. One client per device."""
import csv
import json
import os
import secrets
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from threading import Event

import paho.mqtt.client as mqtt

from backend.store import connect, register
from .checks import telemetry
from .report import SIZES, report

ROOT = Path("/evidence")


def plan(size, seconds):
    devices = [f"sim-{i:03}" for i in range(1, size + 1)]
    for seq in range(1, seconds + 1):
        for device in devices:
            yield device, seq, False
        if size == 100:
            yield devices[(seq - 1) % size], seq, True


def client_for(device, stack):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=device)
    client.username_pw_set(device, os.environ["SIM_PASSWORD"] + "-" + device)
    connected = Event()

    def on_connect(client, userdata, flags, reason, properties):
        if not reason.is_failure:
            connected.set()

    client.on_connect = on_connect
    client.connect("mq", 1883)
    client.loop_start()
    stack.callback(client.loop_stop)
    stack.callback(client.disconnect)
    return client, connected


def resources():
    # Aggregate Linux guest CPUs and available memory, including the services.
    cpu = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    mem = {k: int(v.split()[0]) for k, v in
           (line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())}
    return sum(cpu), cpu[3] + cpu[4], (mem["MemTotal"] - mem["MemAvailable"]) / 1024


def wait_until(deadline):
    time.sleep(max(0, (deadline - time.monotonic_ns()) / 1e9))


def trial(size, seconds, dest):
    run = secrets.randbelow(2**31) + 100
    out = dest / str(size)
    out.mkdir()
    entries = list(plan(size, seconds))
    devices = sorted({d for d, _, _ in entries})
    with (out / "plan.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["device_id", "run_id", "seq", "resend"])
        writer.writerows((d, run, seq, int(dup)) for d, seq, dup in entries)
    print(f"run {run}: {size} Python clients, {seconds}s, {len(entries)} sends")
    with connect() as db, ExitStack() as stack:
        for device in devices:
            register(db, device, run, "simulation", 1000)
        clients = {d: client_for(d, stack) for d in devices}
        for client, ready in clients.values():
            if not ready.wait(10):
                raise RuntimeError("client failed to connect")
        sent_file = stack.enter_context((out / "sent.csv").open("w", buffering=1))
        sent = csv.writer(sent_file)
        sent.writerow(["device_id", "run_id", "seq", "resend", "utc_ns", "monotonic_ns", "lag_ms"])
        host = csv.writer(stack.enter_context((out / "host.csv").open("w", buffering=1)))
        host.writerow(["second", "cpu_percent", "used_mib"])
        before, idle, _ = resources()
        start = time.monotonic_ns()
        per_second = size + int(size == 100)
        pending = []
        for i, (device, seq, duplicate) in enumerate(entries):
            if i % per_second == 0:
                target = start + (seq - 1) * 10**9
                wait_until(target)
                if i:
                    now, free, used = resources()
                    host.writerow([seq-1, 100 * (1 - (free-idle)/(now-before)), used])
                    before, idle = now, free
                    if (seq-1) % 60 == 0:
                        print(f"{size} devices: {seq-1}s")
                for info in pending:
                    info.wait_for_publish(5)
                    if not info.is_published():
                        raise RuntimeError("no PUBACK")
                pending.clear()
            data = telemetry(run, seq, cycle_id=1+(seq-1)//60)
            raw = json.dumps(data, separators=(",", ":"))
            utc, mono = time.time_ns(), time.monotonic_ns()
            info = clients[device][0].publish(f"edgesense/v1/{device}/telemetry", raw, qos=1)
            pending.append(info)
            sent.writerow((device, run, seq, int(duplicate), utc, mono, (mono-target)/1e6))
        wait_until(start + seconds * 10**9)
        now, free, used = resources()
        host.writerow([seconds, 100 * (1 - (free-idle)/(now-before)), used])
        for info in pending:
            info.wait_for_publish(5)
            if not info.is_published():
                raise RuntimeError("last PUBACK missing")
        elapsed = (time.monotonic_ns() - start) / 1e9
        (out / "timing.json").write_text(json.dumps(dict(run=run, devices=size, seconds=seconds,
            elapsed=elapsed, start_ns=start, cpus=os.cpu_count(), python=sys.version), indent=2))
        print(f"run {run}: all PUBACKs, elapsed {elapsed:.3f}s")
    # Drain outstanding deliveries, preserve the full key export even on loss.
    with connect() as db:
        for attempt in range(30):
            result = db.execute("SELECT device_id,run_id,seq,received_at FROM events WHERE run_id=%s "
                                "ORDER BY device_id,seq", (run,)).fetchall()
            if len(result) >= size * seconds:
                break
            time.sleep(1)
        with (out / "stored.csv").open("w") as f:
            writer = csv.writer(f)
            writer.writerow(["device_id", "run_id", "seq", "received_at"])
            writer.writerows(row.values() for row in result)
        print(f"run {run}: PostgreSQL {len(result)} rows")


if __name__ == "__main__":
    quick = sys.argv[1:] == ["--smoke"]
    dest = ROOT / ("smoke" if quick else "s4") / str(time.time_ns())
    dest.mkdir(parents=True)
    print(dest)
    for size in SIZES:
        trial(size, 3 if quick else 600, dest)
    report(dest, 3 if quick else 600)
