"""Drive the MQTT lab at 1 Hz over ST-LINK VCP, with a gap only for P2-05."""

import argparse
import ipaddress
import json
import time
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

from .board import exchange, open_vcp
from .h1 import checked_file
from .metrics import live_frames
from .rounds import ROUNDS


def send(batch, s2, port, run, boost=False, ten_rounds=False):
    if not 3 <= run <= 0xffffffff:
        raise ValueError("choose a fresh u32 run ID >= 3")
    source = checked_file(s2, "features.bin", "fixtures.sha256")
    version = (batch / "version.txt").read_text().strip()
    dest = Path("artifacts/replays") / str(run)
    dest.mkdir(parents=True, exist_ok=False)
    prefix = b"ER" + version.encode()
    print(f"Evidence: {dest}", flush=True)
    with open_vcp(port) as vcp, (dest / "uart.jsonl").open("x") as log, \
            (dest / "received.bin").open("xb") as capture:
        vcp.reset_input_buffer()
        start = time.monotonic()
        cycles = ROUNDS + 1 if ten_rounds else 2
        for index, frame in enumerate(islice(live_frames(source, run), cycles * 60)):
            if index == 24 and not (boost or ten_rounds):
                continue
            time.sleep(max(0, start + index - time.monotonic()))
            reply = exchange(vcp, frame)
            info = vcp.read(6)
            capture.write(reply + info)
            if reply != prefix + frame or len(info) != 6:
                raise ValueError(f"invalid MQTT firmware receipt at index {index}")
            row = dict(received_at=datetime.now(UTC).isoformat(), version=version, port=port,
                       run_id=run, index=index, carrier=info[0], mqtt=info[1],
                       ip=str(ipaddress.IPv4Address(info[2:])))
            print(json.dumps(row), file=log, flush=True)
            if index % 15 == 0 or index % 60 == 59:
                print(row, flush=True)
            if not all(info[:2]):
                raise RuntimeError(f"network not ready: {row}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("s2", type=Path)
    parser.add_argument("port")
    parser.add_argument("run", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--boost", action="store_true", help="P2-08: replay both cycles intact")
    mode.add_argument("--ten-rounds", action="store_true",
                      help="P2-10: ten source cycles and one final observation cycle")
    args = parser.parse_args()
    send(args.batch, args.s2, args.port, args.run, args.boost, args.ten_rounds)
