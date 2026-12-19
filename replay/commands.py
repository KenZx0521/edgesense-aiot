"""P2-06/07 inputs for the Arm command state machine, in device milliseconds."""

import json
import struct
import sys
from pathlib import Path


def boost(**changes):
    request = dict(cmd_id="c104", run_id=7, cycle_id=412, action="BOOST",
                   interval_ms=1000, duration_s=30, ttl_ms=10000)
    request.update(changes)
    return json.dumps(request, separators=(",", ":"))


# Each policy case starts independently after cycle 412 ends at 60,000 ms.
# The timeline shares one state across all requests, including after restoration.
POLICY = [
    ("at_end", 60000, boost(), "apply"),
    ("valid", 63200, boost(), "apply"),
    ("wrong_run", 63200, boost(run_id=6), "reject"),
    ("old_cycle", 63200, boost(cycle_id=411), "reject"),
    ("future_cycle", 63200, boost(cycle_id=413), "reject"),
    ("at_limit", 70000, boost(), "apply"),
    ("expired", 70001, boost(), "reject"),
    ("action", 63200, boost(action="KEEP"), "reject"),
    ("interval", 63200, boost(interval_ms=999), "reject"),
    ("duration", 63200, boost(duration_s=31), "reject"),
    ("ttl", 63200, boost(ttl_ms=10001), "reject"),
    ("short_ttl", 63200, boost(ttl_ms=9999), "reject"),
]
TIMELINE = [
    ("first", 63200, boost(), "apply"),
    ("retry", 65200, boost(), "replay"),
    ("conflict", 66200, boost(cmd_id="c105"), "reject"),
    ("changed_payload", 67200, boost(duration_s=60), "reject"),
    ("late_retry", 70001, boost(), "replay"),
    ("before_restore", 93199, boost(), "replay"),
    ("restored", 93200, boost(), "replay"),
    ("after_restore", 94000, boost(cmd_id="c105"), "reject"),
]


def generate(out):
    for name, cases in (("policy", POLICY), ("timeline", TIMELINE)):
        with (out / f"{name}.bin").open("wb") as f:
            for _, now, payload, _ in cases:
                # Only the injected clock and exact cmd payload go to QEMU.
                f.write(struct.pack("<I", now) + payload.encode("ascii") + b"\0")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
