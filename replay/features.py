"""S2 reference statistics from UCI rows, independent of the Arm implementation."""

import csv
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .uart import CHANNELS, SECONDS
from .uci import cycle_frames, parse_row

RUN = 2  # Extend the frozen Phase 1 UCI fixture, never a live replay ID.
CYCLES = range(1, 31)
FIELDS = [f"{name}_{stat}" for name in CHANNELS for stat in ("mean", "std", "min", "max")]
TOLERANCE = 0.0001


def reference(channels):
    """Reduce each complete channel in float64, in UART v1 channel order."""
    result = []
    for name, hz in CHANNELS.items():
        x = np.asarray(channels[name], dtype=np.float64)
        if x.shape != (hz * SECONDS,) or not np.isfinite(x).all():
            raise ValueError(f"{name}: expected a complete, finite cycle")
        result.extend((x.mean(), x.std(ddof=0), x.min(), x.max()))
    return tuple(result)


def generate(path, out):
    constants = {name: np.full(hz * SECONDS, i, dtype=np.float32)
                 for i, (name, hz) in enumerate(CHANNELS.items(), 1)}
    check = reference(constants)
    if check != tuple(x for i in range(1, 7) for x in (i, 0, i, i)):
        raise ValueError("constant signal reference mismatch")

    with ZipFile(path) as archive, ExitStack() as stack:
        files = {name: stack.enter_context(archive.open(name + ".txt")) for name in CHANNELS}
        wire = stack.enter_context((out / "features.bin").open("wb"))
        table = csv.writer(stack.enter_context((out / "features_reference.csv").open("w", newline="")))
        table.writerow(["cycle_id", *FIELDS])
        for cycle in CYCLES:
            channels = {name: parse_row(name, cycle, files[name].readline(), hz * SECONDS)
                        for name, hz in CHANNELS.items()}
            table.writerow([cycle, *reference(channels)])
            wire.writelines(cycle_frames(RUN, cycle, channels))
    schema = {
        "version": 1, "run_id": RUN, "cycles": list(CYCLES), "fields": FIELDS,
        "samples": {name: hz * SECONDS for name, hz in CHANNELS.items()},
        "input": "UART v1 float32", "reference": "NumPy float64, population std (ddof=0)",
        "limit": f"abs(actual - reference) <= {TOLERANCE} * max(1, abs(reference))",
        "constant_check": check,
    }
    (out / "features_schema.json").write_text(json.dumps(schema, indent=2) + "\n")
    print(f"P2-01: constants PASS, {len(CYCLES)} cycles x {len(FIELDS)} reference features")


if __name__ == "__main__":
    generate(Path("data/raw/uci.zip"), Path(sys.argv[1]))
