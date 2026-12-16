"""Run the Arm Ztests and reconcile the observed counts with the case cards."""

import csv
import json
import subprocess
import sys
from pathlib import Path

from .board import compare
from .uart import vectors


def console(out):
    command = ["west", "build", "-d", str(out / "qemu"), "-t", "run"]
    with (out / "console.log").open("w") as log, subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True,
    ) as process:
        for line in process.stdout:
            log.write(line)
            log.flush()
            if not line.startswith(("RECEIPT ", "FEATURE ")):
                print(line, end="", flush=True)
            if "PROJECT EXECUTION" in line:
                process.stdin.write("\x01x")  # QEMU monitor exit
                process.stdin.flush()
        if process.wait():
            raise RuntimeError("QEMU failed")
    return (out / "console.log").read_text()


def reconcile(out, log):
    if "PROJECT EXECUTION SUCCESSFUL" not in log:
        raise ValueError("missing Ztest success")
    lines = log.splitlines()
    receipt, = [bytes.fromhex(s.removeprefix("RECEIPT ")) for s in lines if s.startswith("RECEIPT ")]
    version = (out / "version.txt").read_bytes().strip()
    compare(b"ER" + version + vectors()[0], receipt, out / "golden.csv")
    if "REJECT version=1 second=1 length=1 reserved=1 crc=1" not in lines:
        raise ValueError("missing rejection evidence")
    observations = {}
    for line in lines:
        if line.startswith("CASE "):
            _, name, *counts = line.split()
            observations[name] = list(map(int, counts))
    with (out / "segments.csv").open("w", newline="") as f:
        table = csv.writer(f)
        table.writerow(["mode", "frames", "expected", "order_and_content_match"])
        for mode in ("whole", "split", "paired"):
            if observations[mode] != [120, 0, 0, 0, 60, 1, 0, 0, 60]:
                raise ValueError(f"segmentation mismatch: {mode}")
            table.writerow([mode, observations[mode][0], 120, True])
    with (out / "recovery.csv").open("w", newline="") as f:
        table = csv.writer(f)
        table.writerow(["case", "parsed", "valid", "parse_rate", "rejected", "bad", "reject_rate",
                        "duplicates", "unique", "complete", "missing", "next_first_sec", "next_unique"])
        for name in ("gap", "duplicate", "second", "crc"):
            card = json.loads((out / f"{name}.json").read_text())
            accepted, dup, sec, crc, unique, complete, mask, first, recovered = observations[name]
            missing = [i for i in range(60) if mask & (1 << i)]
            parsed = accepted + dup  # a duplicate is valid on the wire, counted once downstream
            valid, bad = card["valid_frames"], card["bad_frames"]
            if (parsed != valid or dup != card["duplicates"] or unique != card["unique"]
                    or complete != card["complete"] or missing != card["missing"]
                    or sec != (card["reject"] == "second") or crc != (card["reject"] == "crc")
                    or first != card["next_first_sec"] or recovered != card["next_unique"]):
                raise ValueError(f"case mismatch: {name}")
            rate = (crc + sec) / bad if bad else "N/A"
            table.writerow([name, parsed, valid, parsed / valid, crc + sec, bad, rate, dup, unique,
                            bool(complete), missing, first, recovered])
            print(f"{name}: parsed {parsed}/{valid}, rejected {crc+sec}/{bad} ({rate}), "
                  f"unique {unique}, missing {missing}, recovered at 2:{first} ({recovered}/60)")
    (out / "qemu_receipt.bin").write_bytes(receipt)


if __name__ == "__main__":
    batch = Path(sys.argv[1])
    reconcile(batch, console(batch))
    print("S1/S3 PASS. P1-10 requires the physical board.")
