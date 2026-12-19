"""Audit a full-speed physical capture against its frozen Phase 2 batch."""

import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

from .metrics import TRAILER, decode, live_frames
from .uart import SIZE
from .s2 import FIELDS, TOLERANCE

UNITS = {"B": 1, "KB": 1024, "MB": 1024**2}


def memory_regions(batch):
    log = (batch / "stm32.log").read_text()
    mapping = (batch / "stm32/zephyr/zephyr.map").read_text()
    regions = {}
    for name, used, unit, size, scale in re.findall(
            r"^\s*(FLASH|RAM|ITCM|DTCM|SRAM[0-4]):\s+(\d+) (\w+)\s+(\d+) (\w+)", log, re.M):
        address, length = re.search(rf"^{name}\s+(0x\w+)\s+(0x\w+)", mapping, re.M).groups()
        capacity = int(size) * UNITS[scale]
        occupied = int(used) * UNITS[unit]
        if int(length, 16) != capacity or occupied > capacity:
            raise ValueError(f"invalid capacity for {name}")
        regions[name] = dict(address=address, capacity=capacity, used=occupied, free=capacity-occupied)
    if len(regions) != 9 or not regions["FLASH"]["used"] or not regions["RAM"]["used"]:
        raise ValueError("missing H753ZI memory regions")
    # SRAM0 is the linker's second name for the same AXI SRAM.
    if regions["RAM"]["address"] != regions["SRAM0"]["address"] or regions.pop("SRAM0")["used"]:
        raise ValueError("unexpected AXI SRAM allocation")
    return regions


def checked_file(batch, name, manifest):
    data = (batch / name).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if not any(line.split()[0] == digest and line.split()[-1].split("/")[-1] == name
               for line in (batch / manifest).read_text().splitlines()):
        raise ValueError(f"invalid batch digest for {name}")
    return data


def table(dest, name, rows):
    with (dest / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def verify(batch, dest):
    device = json.loads((dest / "device.json").read_text())
    version = (batch / "version.txt").read_text().strip()
    if version != device["version"] or device["board"] != "nucleo_h753zi":
        raise ValueError("wrong board or firmware")
    prefix = b"ER" + version.encode()
    source = checked_file(batch, "features.bin", "fixtures.sha256")
    reference = checked_file(batch, "features_reference.csv", "features.sha256")
    header, *rows = csv.reader(reference.decode().splitlines())
    if header != ["cycle_id", *FIELDS] or len(rows) != 30:
        raise ValueError("invalid feature reference")
    run = int(dest.name)
    if run < 3 or (dest / "replay.bin").read_bytes() != b"".join(live_frames(source, run)):
        raise ValueError("replay differs from S2")
    with (dest / "timing.csv").open() as f:
        timing = list(csv.DictReader(f))
    capture = (dest / "received.bin").read_bytes()
    stride = len(prefix) + SIZE + TRAILER
    if len(timing) != 1800 or len(capture) != stride * 1800:
        raise ValueError("incomplete capture")
    frames, cycles, differences = [], [], []
    stacks = {}
    previous = None
    restarts = 0
    for i, (frame, t) in enumerate(zip(live_frames(source, run), timing, strict=True)):
        cycle, sec = i // 60 + 1, i % 60
        raw = capture[i * stride:(i + 1) * stride]
        if raw[:-TRAILER] != prefix + frame or t["match"] != "True":
            raise ValueError(f"receipt mismatch at frame {i}")
        sent, received = float(t["sent_s"]), float(t["received_s"])
        if ([int(t[k]) for k in ("run_id", "cycle_id", "sec", "scheduled_s")] != [run, cycle, sec, i]
                or not i <= sent <= received < i + 1):
            raise ValueError(f"missed original-speed slot {i}")
        counters, samples, values = decode(raw[-TRAILER:])
        seq, ms, hz, ticks, peak, overflow, lost, unique, complete, cache, count = counters
        if previous and (seq != previous["seq"] + 1 or ms <= previous["uptime_ms"]):
            restarts += 1
        if not hz or not ticks or not 0 < peak <= 4096 or (unique, complete) != (sec+1, int(sec == 59)):
            raise ValueError(f"invalid board counters at frame {i}")
        names = set()
        for label, size, unused in samples:
            name = label.partition(b"\0")[0].decode()
            if not name or name in names or not 0 < unused <= size:
                raise ValueError(f"invalid stack measurement at frame {i}")
            names.add(name)
            stack = stacks.setdefault(name, dict(capacity=size, free=unused))
            if size != stack["capacity"]:
                raise ValueError("stack size changed")
            stack["free"] = min(stack["free"], unused)
            stack["used"] = size - stack["free"]
        if names != {"main", "idle"} or count != len(names):
            raise ValueError("unexpected thread set")
        previous = dict(cycle_id=cycle, sec=sec, seq=seq, uptime_ms=ms, cpu_hz=hz,
                        ticks=ticks, processing_us=ticks * 1e6 / hz, peak_bytes=peak,
                        overflow_events=overflow, dropped_bytes=lost, cache_bits=cache,
                        **{name + "_free": stacks[name]["free"] for name in sorted(names)})
        frames.append(previous)
        if complete:
            cycles.append(dict(cycle_id=cycle, unique=unique, missing=60-unique,
                               restarts_total=restarts, overflows_total=overflow,
                               dropped_bytes_total=lost, peak_bytes=peak))
            row = rows[cycle - 1]
            if int(row[0]) != cycle:
                raise ValueError("reference cycle mismatch")
            for field, actual, ref in zip(FIELDS, values, map(float, row[1:]), strict=True):
                error = abs(actual - ref)
                limit = TOLERANCE * max(1, abs(ref))
                differences.append(dict(cycle_id=cycle, field=field, reference=ref, board=actual,
                                        abs_error=error, limit=limit,
                                        passed=math.isfinite(error) and error <= limit))
    table(dest, "frames.csv", frames)
    table(dest, "cycles.csv", cycles)
    table(dest, "features_diff.csv", differences)
    times = sorted(f["processing_us"] for f in frames)
    duration = (frames[-1]["uptime_ms"] - frames[0]["uptime_ms"]) / 1000
    failed = sum(not d["passed"] for d in differences)
    report = dict(run_id=run, version=version, frames=len(frames), cycles=len(cycles),
                  features=len(differences), failed=failed, worst=max(differences, key=lambda d: d["abs_error"]),
                  restarts=restarts, overflows=max(f["overflow_events"] for f in frames),
                  dropped_bytes=max(f["dropped_bytes"] for f in frames),
                  queue_peak=max(f["peak_bytes"] for f in frames), queue_capacity=4096,
                  cpu_hz=sorted({f["cpu_hz"] for f in frames}), cache_bits=sorted({f["cache_bits"] for f in frames}),
                  board_span_s=duration, board_fps=1799/duration if duration > 0 else 0,
                  host_fps=1799/(float(timing[-1]["received_s"]) - float(timing[0]["received_s"])),
                  max_send_delay_s=max(float(t["sent_s"]) - i for i, t in enumerate(timing)),
                  p50_us=times[899], p95_us=times[1709], max_us=times[-1],
                  stacks=stacks, memory=memory_regions(batch))
    report["passed"] = not (failed or restarts or report["overflows"] or report["dropped_bytes"])
    (dest / "resources.json").write_text(json.dumps(report, indent=2) + "\n")
    if not report["passed"]:
        raise ValueError("H1 capture failed, see resources.json")
    print("P2-03/P2-04 PASS", report)
    return report


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
