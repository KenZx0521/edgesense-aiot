"""Compare Arm cycle results with the independent S2 reference."""

import csv
import json
import math
import struct
import sys
from pathlib import Path

from .features import CYCLES, FIELDS, RUN, TOLERANCE

VECTOR = struct.Struct("<24f")
CASES = {
    "whole": [1, 2], "split": [1, 2], "paired": [1, 2], "duplicate": [1, 2],
    "gap": [2], "second": [2], "crc": [2],
}


def read_results(log):
    if "PROJECT EXECUTION SUCCESSFUL" not in log:
        raise ValueError("missing Ztest success")
    results = {}
    for line in log.splitlines():
        if not line.startswith("FEATURE "):
            continue
        _, name, run, cycle, data = line.split()
        key = (name, int(cycle))
        raw = bytes.fromhex(data)
        if int(run) != RUN or key in results or len(raw) != VECTOR.size:
            raise ValueError(f"invalid or repeated feature result: {name} {run} {cycle}")
        results[key] = raw

    expected = {("s2", cycle) for cycle in CYCLES}
    expected.update((name, cycle) for name, cycles in CASES.items() for cycle in cycles)
    if results.keys() != expected:
        raise ValueError(f"missing or unexpected feature results: {expected ^ results.keys()}")
    for name, cycles in CASES.items():
        for cycle in cycles:
            if results[name, cycle] != results["s2", cycle]:
                raise ValueError(f"{name} cycle {cycle} differs from the clean replay")
    return {cycle: VECTOR.unpack(results["s2", cycle]) for cycle in CYCLES}


def verify(out):
    observed = read_results((out / "console.log").read_text())
    with (out / "features_reference.csv").open() as f:
        header, *rows = csv.reader(f)
    if header != ["cycle_id", *FIELDS] or [int(row[0]) for row in rows] != list(CYCLES):
        raise ValueError("reference fields or cycle IDs differ from S2")

    comparisons = []
    for row in rows:
        cycle = int(row[0])
        for field, ref, actual in zip(FIELDS, map(float, row[1:]), observed[cycle], strict=True):
            if not math.isfinite(ref) or not math.isfinite(actual):
                raise ValueError(f"non-finite feature: cycle {cycle} {field}")
            error = abs(actual - ref)
            limit = TOLERANCE * max(1, abs(ref))
            comparisons.append({
                "cycle_id": cycle, "field": field, "reference": ref, "qemu": actual,
                "abs_error": error, "limit": limit, "passed": error <= limit,
            })

    with (out / "features_diff.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=comparisons[0].keys())
        writer.writeheader()
        writer.writerows(comparisons)
    worst = max(comparisons, key=lambda row: row["abs_error"])
    failed = sum(not row["passed"] for row in comparisons)
    summary = {
        "run_id": RUN, "compared": len(comparisons), "failed": failed,
        "max_abs_error": worst, "cycles_matching_clean_replay": CASES,
    }
    (out / "features_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Max absolute error {worst['abs_error']:.10g} at cycle {worst['cycle_id']} "
          f"{worst['field']} (limit {worst['limit']:.10g})")
    if failed:
        raise ValueError(f"{failed} of {len(comparisons)} features outside tolerance")
    print(f"P2-02/S2 PASS: {len(comparisons)} features. Gap: only cycle 2, bitwise match.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
