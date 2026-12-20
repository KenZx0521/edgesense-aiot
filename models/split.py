"""Freeze experiment A groups before computing any candidate model."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from replay.uart import CHANNELS, SECONDS
from replay.uci import ROWS, parse_row
from scripts.check_data import verify

SEED = 20261220
BLOCK = 30
EPS = 1e-4
PARTS = ("train", "validation", "test")
TARGET = np.array([.6, .2, .2])
ARCHIVE = Path("data/raw/uci.zip")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_raw(archive):
    # Only grouping uses the full corpus. Never persist a test feature matrix.
    channels = {}
    for name, hz in CHANNELS.items():
        values = np.empty((ROWS, hz * SECONDS), dtype=np.float32)
        with archive.open(name + ".txt") as f:
            for row in range(1, ROWS + 1):
                values[row-1] = parse_row(name, row, f.readline(), values.shape[1])
            if f.readline():
                raise ValueError("unexpected extra channel row")
        channels[name] = values
    with archive.open("profile.txt") as f:
        labels = np.array([int(parse_row("profile", row, line, 5)[2])
                           for row, line in enumerate(f, 1)])
    if len(labels) != ROWS:
        raise ValueError("profile misalignment")
    return channels, labels


def near_pairs(channels):
    """All aligned samples must match to 1e-4 times max(1, |x|, |y|).

    First reject impossible pairs using a fixed subset of aligned samples.
    This only eliminates pairs that already fail the full comparison.
    """
    def matches(x, y):
        return np.abs(x-y) <= EPS * np.maximum(1, np.maximum(np.abs(x), np.abs(y)))
    probes = np.column_stack([x[:, [0, x.shape[1] // 2, -1]] for x in channels.values()])
    for i, row in enumerate(probes):
        for j in np.flatnonzero(matches(probes[:i], row).all(axis=1)):
            if all(matches(x[i], x[j]).all() for x in channels.values()):
                yield int(j)+1, i+1


def group_ids(n, pairs):
    groups = np.arange(n) // BLOCK + 1
    for left, right in pairs:
        a, b = sorted((groups[left-1], groups[right-1]))
        if a != b:
            groups[groups == b] = a
    return groups


def assign(groups, labels):
    """Choose by class counts only. The public S2 fixture stays in validation."""
    ids, inverse = np.unique(groups, return_inverse=True)
    if len(ids) < 3:
        raise ValueError("not enough disjoint groups")
    counts = np.zeros((len(ids), 3), dtype=int)
    np.add.at(counts, (inverse, labels), 1)
    total = counts.sum(axis=0)
    rng = np.random.default_rng(SEED)
    size = max(1, round(len(ids) * .2))
    best = None
    for _ in range(10000):
        # Group 1 includes the 30 rows already exercised on hardware.
        order = rng.permutation(np.arange(1, len(ids)))
        parts = np.zeros(len(ids), dtype=int)
        parts[0] = 1
        parts[order[:size-1]] = 1
        parts[order[size-1:2*size-1]] = 2
        observed = np.array([counts[parts == i].sum(axis=0) for i in range(3)])
        error = ((observed / total.clip(min=1) - TARGET[:, None])**2).sum()
        error += ((observed.sum(axis=1) / len(labels) - TARGET)**2).sum()
        cost = (int((observed == 0).sum()), float(error))
        if best is None or cost < best[0]:
            best = cost, parts
    return best[1][inverse]


def freeze(path, out):
    archive_sha = verify(path)
    with ZipFile(path) as archive:
        channels, labels = read_raw(archive)
    pairs = list(near_pairs(channels))
    groups = group_ids(ROWS, pairs)
    parts = assign(groups, labels)
    split = out / "split.csv"
    with split.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["cycle_id", "block", "group_id", "split"])
        for row, (group, part) in enumerate(zip(groups, parts, strict=True), 1):
            writer.writerow([row, 1+(row-1)//BLOCK, group, PARTS[part]])
    summary = {}
    for i, name in enumerate(PARTS):
        selected = parts == i
        counts = np.bincount(labels[selected], minlength=3)
        summary[name] = dict(rows=int(selected.sum()), groups=len(set(groups[selected])),
                             classes=counts.tolist(), ratios=(counts / selected.sum()).tolist(),
                             missing_classes=np.flatnonzero(counts == 0).tolist())
    metadata = dict(seed=SEED, block=BLOCK, tolerance=EPS, near_pairs=pairs, splits=summary,
                    archive_sha256=archive_sha, split_sha256=digest(split))
    (out / "split.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    freeze(ARCHIVE, Path(sys.argv[1]))
