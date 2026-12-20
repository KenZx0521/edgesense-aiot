"""P4-08. Evaluate the locked forest once. Never fit, rank or select candidates here."""
import argparse
import csv
import json
import platform
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import sklearn

from backend.classify import LOCK as MODEL_LOCK, classifier
from replay.features import reference
from replay.s2 import CYCLES, FIELDS, TOLERANCE
from replay.uart import CHANNELS, SECONDS
from replay.uci import parse_row
from replay.verify_features import read_results
from . import experiment
from .baseline import write_csv
from .split import ARCHIVE, digest


def samples(count):
    """Reconstruct full float32 cycles from the same frozen S2 inputs for A and C."""
    if digest(ARCHIVE) != json.loads(experiment.LOCK.read_text())["archive_sha256"]:
        raise ValueError("UCI archive changed")
    with ZipFile(ARCHIVE) as archive, ExitStack() as stack:
        files = {ch: stack.enter_context(archive.open(ch + ".txt")) for ch in CHANNELS}
        for cycle in range(1, count + 1):
            yield cycle, {ch: parse_row(ch, cycle, files[ch].readline(), hz * SECONDS)
                          for ch, hz in CHANNELS.items()}


def board_features(path):
    with path.open() as file:
        rows = list(csv.DictReader(file))
    if [(int(r["cycle_id"]), r["field"]) for r in rows] != [
            (cycle, field) for cycle in CYCLES for field in FIELDS]:
        raise ValueError("incomplete or reordered board features")
    return np.array([float(r["board"]) for r in rows]).reshape(len(CYCLES), -1)


def compare(ref, actual):
    if actual.shape != ref.shape or not np.isfinite(actual).all():
        raise ValueError("invalid firmware features")
    error = np.abs(ref - actual)
    limit = TOLERANCE * np.maximum(1, np.abs(ref))
    i, j = np.unravel_index(error.argmax(), error.shape)
    return dict(compared=error.size, failed=int((error > limit).sum()),
                worst=dict(cycle_id=CYCLES[i], field=FIELDS[j], reference=float(ref[i, j]),
                           actual=float(actual[i, j]), error=float(error[i, j]), limit=float(limit[i, j])))


def parity(model, p2, board):
    qemu = read_results((p2 / "console.log").read_text())
    ref = np.array([reference(data) for _, data in samples(len(CYCLES))])
    features = {"qemu": np.array([qemu[i] for i in CYCLES])}
    if board:
        features["board"] = board_features(board / "features_diff.csv")
    predictions = {"reference": model.predict(ref)}
    summary = {}
    for name, matrix in features.items():
        summary[name] = compare(ref, matrix)
        predictions[name] = model.predict(matrix)
        summary[name]["different_cycles"] = [
            cycle for i, cycle in enumerate(CYCLES)
            if predictions[name][i] != predictions["reference"][i]]
    rows = [dict(cycle_id=cycle, **{name: int(p[i]) for name, p in predictions.items()})
            for i, cycle in enumerate(CYCLES)]
    return rows, summary


def eligible(s2, baseline, forest):
    recall = forest["severe"]["recall"]
    return bool(s2 and recall is not None and recall >= .85 and
                forest["macro_f1"] > baseline["macro_f1"])


def report(y, pred, flags):
    result = experiment.metrics(y, pred, flags)
    result["classes"] = np.bincount(y, minlength=3).tolist()
    result["groups"] = {}
    for flag in (0, 1):
        mask = flags == flag
        if mask.any():
            group = experiment.metrics(y[mask], pred[mask], flags[mask])
            group.pop("by_stability")
            group["classes"] = np.bincount(y[mask], minlength=3).tolist()
            result["groups"][str(flag)] = group
        else:
            result["groups"][str(flag)] = None
    return result


def run(out, trained, p2, board=None):
    version, forest = classifier(trained)
    lock = json.loads(experiment.LOCK.read_text())
    if (forest.classes_.tolist() != experiment.LABELS
            or forest.get_params() != json.loads(MODEL_LOCK.read_text())["params"]):
        raise ValueError("classifier contract mismatch")
    checks, firmware = parity(forest, p2, board)
    sources = [MODEL_LOCK, experiment.SPLIT, experiment.LOCK, p2 / "console.log",
               Path(__file__), Path(experiment.__file__), Path("replay/features.py")]
    if board:
        sources.append(board / "features_diff.csv")
    out.mkdir(parents=True, exist_ok=False)
    experiment.save_json(out / "run.json", dict(
        version=version, archive=lock["archive_sha256"], python=platform.python_version(),
        sklearn=sklearn.__version__, numpy=np.__version__, sha256={str(p): digest(p) for p in sources}))
    write_csv(out / "A_firmware.csv", checks)

    ids, x, y, flags = experiment._read_partition("test")
    majority = int(np.argmax(lock["splits"]["train"]["classes"]))
    scores = forest.predict_proba(x)
    pred = forest.classes_[scores.argmax(axis=1)]
    rows = [dict(cycle_id=cycle, split="test", label=int(label), stability_flag=int(flag),
                 majority=majority, prediction=int(guess), error=guess != label,
                 p0=p[0], p1=p[1], p2=p[2])
            for cycle, label, flag, guess, p in zip(ids, y, flags, pred, scores, strict=True)]
    write_csv(out / "A_predictions.csv", rows)
    baseline = report(y, np.full_like(y, majority), flags)
    rf = report(y, pred, flags)
    passed = all(v["compared"] == 720 and v["failed"] == 0 for v in firmware.values())
    summary = dict(model=version, rows=len(ids), firmware=firmware, s2=passed, majority=baseline,
                   forest=rf, errors=[r["cycle_id"] for r in rows if r["error"]],
                   eligible=eligible(passed, baseline, rf), automatic_publication=False)
    experiment.save_json(out / "summary.json", summary)
    print("P4-08", json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("trained", type=Path)
    parser.add_argument("p2", type=Path)
    parser.add_argument("--board", type=Path)
    args = parser.parse_args()
    run(args.out, args.trained, args.p2, args.board)
