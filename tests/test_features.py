import csv
import json
import struct
from zipfile import ZipFile

import numpy as np
import pytest

from replay import features, uart, verify_features


def test_reference_channel_order_and_population_statistics():
    channels = {name: np.full(60 * hz, i, dtype=np.float32)
                for i, (name, hz) in enumerate(uart.CHANNELS.items(), 1)}
    # The last channel alternates between -2 and 4. Population variance is 9.
    channels["VS1"][::2] = -2
    channels["VS1"][1::2] = 4
    assert features.reference(channels) == (
        1, 0, 1, 1, 2, 0, 2, 2, 3, 0, 3, 3,
        4, 0, 4, 4, 5, 0, 5, 5, 1, 3, -2, 4,
    )


def test_fixed_batch_has_30_cycles_and_a_separate_constant_check(tmp_path):
    path = tmp_path / "source.zip"
    with ZipFile(path, "w") as archive:
        for name, rate in uart.CHANNELS.items():
            archive.writestr(name + ".txt", "".join(
                "\t".join([str(i)] * (rate * 60)) + "\n" for i in range(1, 32)))

    features.generate(path, tmp_path)
    schema = json.loads((tmp_path / "features_schema.json").read_text())
    assert schema["cycles"] == list(range(1, 31))
    assert schema["constant_check"] == [1, 0, 1, 1, 2, 0, 2, 2, 3, 0, 3, 3,
                                        4, 0, 4, 4, 5, 0, 5, 5, 6, 0, 6, 6]
    with (tmp_path / "features_reference.csv").open() as f:
        header, *rows = csv.reader(f)
    assert header == ["cycle_id", *schema["fields"]]
    assert header[1:5] == ["PS1_mean", "PS1_std", "PS1_min", "PS1_max"]
    assert len(rows) == 30
    assert [float(x) for x in rows[-1]] == [30] + [30, 0, 30, 30] * 6
    wire = (tmp_path / "features.bin").read_bytes()
    assert len(wire) == 1800 * uart.SIZE
    assert wire[-uart.SIZE:] == uart.encode(2, 30, 59, [30] * 312)


@pytest.fixture
def report_batch(tmp_path):
    with (tmp_path / "features_reference.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cycle_id", *features.FIELDS])
        for cycle in range(1, 31):
            writer.writerow([cycle, -100, *([0] * 23)])
    normal = struct.pack("<24f", -100, *([0] * 23)).hex()
    lines = [f"FEATURE s2 2 {i} {normal}" for i in range(1, 31)]
    for name in ("whole", "split", "paired", "duplicate", "gap", "second", "crc"):
        if name not in ("gap", "second", "crc"):
            lines.append(f"FEATURE {name} 2 1 {normal}")
        lines.append(f"FEATURE {name} 2 2 {normal}")
    lines.append("PROJECT EXECUTION SUCCESSFUL")
    (tmp_path / "console.log").write_text("\n".join(lines))
    return tmp_path


def test_report_checks_small_and_large_values_and_locates_worst_error(report_batch):
    # -100 has a limit of 0.01, zero has a limit of 0.0001.
    changed = struct.pack("<24f", -100.005, 0.0002, *([0] * 22)).hex()
    log = report_batch / "console.log"
    lines = log.read_text().splitlines()
    lines[17] = f"FEATURE s2 2 18 {changed}"
    log.write_text("\n".join(lines))
    with pytest.raises(ValueError, match="1 of 720"):
        verify_features.verify(report_batch)
    with (report_batch / "features_diff.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 720
    assert [(r["cycle_id"], r["field"]) for r in rows if r["passed"] == "False"] == [
        ("18", "PS1_std")]
    worst = json.loads((report_batch / "features_summary.json").read_text())["max_abs_error"]
    assert (worst["cycle_id"], worst["field"]) == (18, "PS1_mean")


@pytest.mark.parametrize("old,new", [
    ("FEATURE gap 2 2", "FEATURE gap 2 1"),  # an incomplete cycle emitted features
    ("FEATURE gap 2 2 00", "FEATURE gap 2 2 01"),  # the next cycle was contaminated
    ("FEATURE s2 2 30", "FEATURE s2 2 29"),
    ("FEATURE s2 2 30", "FEATURE s2 3 30"),
    ("PROJECT EXECUTION SUCCESSFUL", "PROJECT EXECUTION FAILED"),
])
def test_invalid_arm_evidence_cannot_pass(report_batch, old, new):
    log = report_batch / "console.log"
    log.write_text(log.read_text().replace(old, new))
    with pytest.raises(ValueError):
        verify_features.verify(report_batch)
