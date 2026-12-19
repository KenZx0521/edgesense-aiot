"""Send a Phase 1 fixture or replay original rows at 1 Hz over binary VCP."""

import argparse
import csv
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import serial
from serial.tools.list_ports import comports

from . import h1
from .metrics import TRAILER, decode, live_frames
from .uart import HEADER, SIZE, vectors

PREFIX = 18  # ER + 16 ASCII characters identifying the firmware sources


def compare(expected, actual, path):
    if len(actual) != len(expected):
        raise ValueError(f"receipt length mismatch: {len(actual)} != {len(expected)}")
    fields = [("version", 0, PREFIX), ("header", PREFIX, PREFIX + HEADER.size)]
    for i in range(312):
        start = PREFIX + HEADER.size + i * 4
        fields.append((f"value_{i}", start, start + 4))
    fields.append(("crc", len(expected) - 4, len(expected)))
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["field", "expected_le_hex", "received_le_hex", "match"])
        for name, start, end in fields:
            a, b = expected[start:end], actual[start:end]
            writer.writerow([name, a.hex(), b.hex(), a == b])
    if actual != expected:
        raise ValueError(f"receipt mismatch, see {path}")


def open_vcp(port):
    return serial.Serial(port, 115200, bytesize=8, parity="N", stopbits=1,
                         timeout=3, write_timeout=2, exclusive=True)


def exchange(vcp, frame):
    if vcp.write(frame) != SIZE:
        raise IOError("short UART write")
    return vcp.read(PREFIX + SIZE)


def first_frame(port, expected, dest):
    golden, _ = vectors()
    if expected[PREFIX:] != golden or not expected.startswith(b"ER"):
        raise ValueError("QEMU golden receipt mismatch")
    with open_vcp(port) as vcp:
        vcp.reset_input_buffer()
        reply = exchange(vcp, golden)
    (dest / "received.bin").write_bytes(reply)
    compare(expected, reply, dest / "comparison.csv")
    print("VCP golden matches QEMU: build, header, 312 values, CRC")


def replay(port, prefix, dest):
    with open_vcp(port) as vcp, (dest / "replay.bin").open("rb") as source, \
            (dest / "received.bin").open("wb") as capture, \
            (dest / "timing.csv").open("w", newline="", buffering=1) as log:
        timing = csv.writer(log)
        timing.writerow(["run_id", "cycle_id", "sec", "scheduled_s", "sent_s", "match", "received_s"])
        vcp.reset_input_buffer()
        start = time.monotonic()
        for index, frame in enumerate(iter(lambda: source.read(SIZE), b"")):
            _, _, sec, run, cycle, _, _ = HEADER.unpack_from(frame)
            time.sleep(max(0, start + index - time.monotonic()))
            sent = time.monotonic() - start
            reply = exchange(vcp, frame)
            raw = vcp.read(TRAILER) if reply == prefix + frame else b""
            received = time.monotonic() - start
            capture.write(reply + raw)
            capture.flush()
            timing.writerow([run, cycle, sec, index, sent, reply == prefix + frame, received])
            if reply != prefix + frame:
                raise ValueError(f"receipt mismatch at cycle {cycle} second {sec}")
            counters, _, _ = decode(raw)
            if index % 60 == 0 or sec == 59:
                print(f"Frame {index+1}, cycle {cycle}, second {sec}, "
                      f"overflows {counters[5]}, dropped bytes {counters[6]}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("port")
    parser.add_argument("--run-id", type=int, help="new UCI replay run (default: P1-10 golden)")
    parser.add_argument("--start", type=int)
    parser.add_argument("--cycles", type=int)
    parser.add_argument("--h1", action="store_true", help="replay all 30 fixed S2 cycles")
    args = parser.parse_args()
    if args.h1 and (args.run_id is None or args.start is not None or args.cycles is not None):
        parser.error("--h1 requires --run-id and fixes the replay range")
    if args.start is None:
        args.start = 1
    if args.cycles is None:
        args.cycles = 2
    expected = (args.batch / "qemu_receipt.bin").read_bytes()
    now = datetime.now(UTC)
    if args.run_id is None:
        dest = args.batch / "board" / now.strftime("%Y%m%dT%H%M%S%fZ")
    else:
        if not 3 <= args.run_id <= 0xffffffff:
            parser.error("choose a new u32 run ID >= 3 (1 and 2 are fixed fixtures)")
        dest = Path("artifacts/replays") / str(args.run_id)
    dest.mkdir(parents=True, exist_ok=False)
    info = next((p for p in comports() if p.device == args.port), None)
    metadata = {"time": now.isoformat(), "batch": str(args.batch), "port": args.port,
                "board": "nucleo_h753zi", "usb": info.hwid if info else None,
                "version": expected[2:PREFIX].decode(), "serial": "115200 8N1"}
    (dest / "device.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Evidence: {dest}")
    if args.run_id is None:
        first_frame(args.port, expected, dest)
    elif args.h1:
        source = h1.checked_file(args.batch, "features.bin", "fixtures.sha256")
        (dest / "replay.bin").write_bytes(b"".join(live_frames(source, args.run_id)))
        replay(args.port, expected[:PREFIX], dest)
        h1.verify(args.batch, dest)
    else:
        from scripts.check_data import verify
        from .uci import prepare

        source = Path("data/raw/uci.zip")
        verify(source)
        prepare(source, dest, args.run_id, args.start, args.cycles)
        replay(args.port, expected[:PREFIX], dest)


if __name__ == "__main__":
    main()
