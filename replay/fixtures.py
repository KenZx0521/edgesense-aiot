"""Frozen, offline Phase 1 fixtures. Faults never modify the UCI replay."""

import hashlib
import json
import sys
import zlib
from pathlib import Path

from .uart import CRC, SECONDS, SIZE, flip_bit, vectors

INJECT = 24


def change_header(frame, offset, value):
    body = bytearray(frame[:-4])
    body[offset] = value
    return bytes(body) + CRC.pack(zlib.crc32(body))


def cases(replay):
    if len(replay) != 2 * SECONDS * SIZE:
        raise ValueError("expected two cycles")
    pos = INJECT * SIZE
    original = replay[pos:pos + SIZE]
    replacements = {
        "gap": b"",
        "duplicate": original * 2,
        "second": change_header(original, 3, 60),
        "crc": flip_bit(original),
    }
    result = {}
    for name, replacement in replacements.items():
        wire = replay[:pos] + replacement + replay[pos + SIZE:]
        bad = int(name in ("second", "crc"))
        complete = name == "duplicate"
        card = {
            "run_id": 2, "cycle": 1, "sec": INJECT, "fault": name,
            "sha256": hashlib.sha256(wire).hexdigest(),
            "valid_frames": len(wire) // SIZE - bad, "bad_frames": bad,
            "reject": name if bad else None, "duplicates": int(complete),
            "unique": 60 if complete else 59, "complete": complete,
            "missing": [] if complete else [INJECT],
            "next_cycle": 2, "next_first_sec": 0, "next_unique": 60,
            "next_sha256": hashlib.sha256(replay[SECONDS * SIZE:]).hexdigest(),
        }
        result[name] = wire, card
    return result


def write(out: Path):
    good, bad = vectors()
    (out / "golden.bin").write_bytes(good)
    (out / "bad_crc.bin").write_bytes(bad)
    # Invalid headers with matching CRCs isolate the validation reason.
    (out / "reject.bin").write_bytes(b"".join([
        bad, change_header(good, 12, 0), change_header(good, 2, 2),
        change_header(good, 3, 60), change_header(good, 14, 1),
    ]))
    replay = (out / "replay.bin").read_bytes()
    batch = cases(replay)
    if batch != cases(replay):
        raise ValueError("fault injection was not reproducible")
    for name, (wire, card) in batch.items():
        (out / f"{name}.bin").write_bytes(wire)
        (out / f"{name}.json").write_text(json.dumps(card, indent=2) + "\n")
    print("UART v1: 1268 B, golden CRC 0x88D91FF3, four reproducible cases")


if __name__ == "__main__":
    from .uci import prepare

    dest = Path(sys.argv[1])
    prepare(Path("data/raw/uci.zip"), dest, run=2)
    write(dest)
