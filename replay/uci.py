"""Validate aligned UCI rows and export original cycles as UART v1."""

import csv
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from .uart import CHANNELS, HEADER, PAYLOAD, SECONDS, encode

ROWS = 2205


def parse_row(name, row, line, width):
    location = f"{name}.txt row {row}"
    if not line:
        raise ValueError(f"{location}: missing row")
    fields = line.rstrip(b"\r\n").split(b"\t")
    if len(fields) != width:
        raise ValueError(f"{location}: expected {width} columns, got {len(fields)}")
    try:
        with np.errstate(over="ignore"):
            values = np.asarray(fields, dtype=np.float32)
    except ValueError:
        for col, field in enumerate(fields, 1):
            try:
                float(field)
            except ValueError:
                raise ValueError(f"{location} col {col}: invalid number {field!r}") from None
        raise ValueError(f"{location}: invalid number") from None
    invalid = np.flatnonzero(~np.isfinite(values))
    if invalid.size:
        raise ValueError(f"{location} col {invalid[0]+1}: non-finite value")
    if name == "profile":
        if fields[2] not in (b"0", b"1", b"2"):
            raise ValueError(f"{location} col 3: invalid leakage label")
        if fields[4] not in (b"0", b"1"):
            raise ValueError(f"{location} col 5: invalid stability flag")
    return values


def cycle_frames(run, cycle, channels):
    blocks = [channels[name].reshape(SECONDS, rate) for name, rate in CHANNELS.items()]
    for sec, values in enumerate(np.concatenate(blocks, axis=1)):
        yield encode(run, cycle, sec, values)


def export(archive, dest, report, rows, start, count):
    widths = {name: hz * SECONDS for name, hz in CHANNELS.items()}
    widths["profile"] = 5
    hashes = {name: hashlib.sha256() for name in widths}
    with ExitStack() as stack:
        files = {}
        for name, width in widths.items():
            if name + ".txt" not in archive.namelist():
                raise ValueError(f"{name}.txt missing")
            files[name] = stack.enter_context(archive.open(name + ".txt"))
            report["files"][name] = {"rows": 0, "columns": width}
        labels = csv.writer(stack.enter_context((dest / "labels.csv").open("w", newline="")))
        labels.writerow(["cycle_id", "leakage", "stability_flag"])
        slices = csv.writer(stack.enter_context((dest / "slices.csv").open("w", newline="")))
        slices.writerow(["run_id", "cycle_id", "sec", *CHANNELS, "crc32"])
        replay = stack.enter_context((dest / "replay.bin").open("wb"))
        for row in range(1, rows + 1):
            data = {}
            for name, stream in files.items():
                line = stream.readline()
                hashes[name].update(line)
                data[name] = parse_row(name, row, line, widths[name])
                report["files"][name]["rows"] += 1
            profile = data.pop("profile")
            labels.writerow([row, int(profile[2]), int(profile[4])])
            if row in (1, (rows + 1) // 2, rows):
                report["spot_checks"][row] = {
                    "leakage": int(profile[2]),
                    "first_last": {k: v[[0, -1]].tolist() for k, v in data.items()},
                }
            if start <= row < start + count:
                frames = list(cycle_frames(report["run_id"], row, data))
                decoded = np.array([PAYLOAD.unpack_from(f, HEADER.size) for f in frames])
                offset = 0
                for name, rate in CHANNELS.items():
                    restored = decoded[:, offset:offset + rate].ravel()
                    if not np.array_equal(restored, data[name]):
                        raise ValueError(f"{name}.txt row {row}: round trip failed")
                    offset += rate
                for sec, frame in enumerate(frames):
                    replay.write(frame)
                    crc = int.from_bytes(frame[-4:], "little")
                    slices.writerow([report["run_id"], row, sec, *CHANNELS.values(), f"{crc:08x}"])
        for name, stream in files.items():
            if stream.readline():
                raise ValueError(f"{name}.txt row {rows+1}: extra row")
            report["files"][name]["sha256"] = hashes[name].hexdigest()


def prepare(path: Path, out: Path, run: int, start=1, count=2, rows=ROWS):
    if not 1 <= start <= start + count - 1 <= rows:
        raise ValueError("replay range outside source data")
    report = {"run_id": run, "first_cycle": start, "cycles": count,
              "values_per_cycle": sum(CHANNELS.values()) * SECONDS,
              "files": {}, "spot_checks": {}, "errors": []}
    try:
        with TemporaryDirectory(dir=out) as tmp, ZipFile(path) as archive:
            dest = Path(tmp)
            export(archive, dest, report, rows, start, count)
            for result in dest.iterdir():
                result.replace(out / result.name)
    except ValueError as exc:
        report["errors"].append(str(exc))
        raise
    finally:
        (out / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
