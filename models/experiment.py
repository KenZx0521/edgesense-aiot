"""Experiment A: separate train and validation commands. No test evaluation here."""
import argparse
import csv
import json
import pickle
import platform
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score

from replay.features import reference
from replay.s2 import FIELDS
from replay.uart import CHANNELS, SECONDS
from replay.uci import ROWS, parse_row
from .split import ARCHIVE, SEED, digest

SPLIT = Path("data/split.csv")
LOCK = Path("data/split.json")
LABELS = [0, 1, 2]


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def load_rows(part):
    if part not in ("train", "validation"):
        raise ValueError("reserved data is sealed outside the P4-08 evaluator")
    return _read_partition(part)


def _read_partition(part):
    lock = json.loads(LOCK.read_text())
    if digest(SPLIT) != lock["split_sha256"] or digest(ARCHIVE) != lock["archive_sha256"]:
        raise ValueError("split or archive changed")
    with SPLIT.open() as f:
        rows = list(csv.DictReader(f))
    if [int(r["cycle_id"]) for r in rows] != list(range(1, ROWS+1)):
        raise ValueError("missing, duplicate or reordered rows")
    x, y, flags, ids = [], [], [], []
    with ZipFile(ARCHIVE) as archive, ExitStack() as stack:
        files = {name: stack.enter_context(archive.open(name + ".txt"))
                 for name in (*CHANNELS, "profile")}
        for row, split in enumerate(rows, 1):
            # ZIP streams are sequential. Discard unselected lines without parsing.
            lines = {name: f.readline() for name, f in files.items()}
            if split["split"] != part:
                continue
            channels = {name: parse_row(name, row, lines[name], hz * SECONDS)
                        for name, hz in CHANNELS.items()}
            profile = parse_row("profile", row, lines["profile"], 5)
            ids.append(row)
            x.append(reference(channels))
            y.append(int(profile[2]))
            flags.append(int(profile[4]))
    matrix = np.asarray(x)
    if matrix.shape != (lock["splits"][part]["rows"], 24) or not np.isfinite(matrix).all():
        raise ValueError("invalid S2 feature matrix")
    if np.bincount(y, minlength=3).tolist() != lock["splits"][part]["classes"]:
        raise ValueError("profile labels do not match frozen class counts")
    return ids, matrix, np.array(y), np.array(flags)


def candidates():
    yield "majority", DummyClassifier(strategy="most_frequent")
    for name, leaf, weight in [("rf", 1, None), ("rf-balanced", 2, "balanced"),
                                ("rf-smooth", 5, "balanced_subsample")]:
        yield name, RandomForestClassifier(n_estimators=300, min_samples_leaf=leaf,
                                            class_weight=weight, random_state=SEED,
                                            max_features="sqrt", n_jobs=1)


def train(out):
    ids, x, y, _ = load_rows("train")
    manifest = dict(seed=SEED, fields=FIELDS, feature_version=1, split_sha256=digest(SPLIT),
                    rows=ids, labels="profile.txt column 3", counts=np.bincount(y).tolist(),
                    python=platform.python_version(), sklearn=sklearn.__version__, numpy=np.__version__,
                    models={})
    for name, model in candidates():
        model.fit(x, y)
        if model.classes_.tolist() != LABELS:
            raise ValueError("training set lacks a class")
        path = out / (name + ".pkl")
        path.write_bytes(pickle.dumps(model, protocol=5))
        manifest["models"][name] = dict(sha256=digest(path), params=model.get_params())
    save_json(out / "training.json", manifest)
    print("P3-08", x.shape, manifest["counts"], list(manifest["models"]))


def load_model(out, name, sha):
    # Only load artifacts generated in this local, private batch.
    path = out / (name + ".pkl")
    if digest(path) != sha:
        raise ValueError("classifier digest mismatch")
    return pickle.loads(path.read_bytes())


def metrics(y, pred, flags):
    confusion = confusion_matrix(y, pred, labels=LABELS)
    if int(confusion.sum()) != len(y):
        raise ValueError("unknown class")
    def severe(mask):
        samples = (y == 2) & mask
        return dict(n=int(samples.sum()), hits=int((pred[samples] == 2).sum()),
                    recall=float((pred[samples] == 2).mean()) if samples.any() else None)
    return dict(matrix=confusion.tolist(), macro_f1=float(f1_score(
        y, pred, labels=LABELS, average="macro", zero_division=0)),
        severe=severe(np.ones_like(flags, dtype=bool)),
        by_stability={str(i): severe(flags == i) for i in [0, 1]})


def rank(metrics):
    recall = metrics["severe"]["recall"]
    return (recall is not None and recall >= .85, metrics["macro_f1"], recall or 0)


def validate(out):
    manifest = json.loads((out / "training.json").read_text())
    if (manifest["split_sha256"] != digest(SPLIT) or manifest["fields"] != FIELDS
            or manifest["sklearn"] != sklearn.__version__):
        raise ValueError("training contract changed")
    ids, x, y, flags = load_rows("validation")
    if set(ids) & set(manifest["rows"]):
        raise ValueError("training rows in validation")
    comparison = {}
    with (out / "A_predictions.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["cycle_id", "split", "model", "label", "stability_flag", "prediction",
                         "p0", "p1", "p2"])
        for name, entry in manifest["models"].items():
            model = load_model(out, name, entry["sha256"])
            scores = model.predict_proba(x)
            pred = model.classes_[scores.argmax(axis=1)]
            comparison[name] = metrics(y, pred, flags)
            for row, label, flag, decision, prob in zip(ids, y, flags, pred, scores, strict=True):
                writer.writerow([row, "validation", name, label, flag, decision, *prob])
    name = max((key for key in comparison if key != "majority"), key=lambda k: rank(comparison[k]))
    sha = manifest["models"][name]["sha256"]
    lock = dict(name=name, sha256=sha, model_version=f"{name}-{sha[:12]}",
                feature_version=1, fields=FIELDS, seed=SEED, split_sha256=digest(SPLIT),
                sklearn=sklearn.__version__, params=manifest["models"][name]["params"],
                selection="severe recall >= 0.85 first, then macro-F1, then severe recall")
    save_json(out / "validation.json", comparison)
    save_json(out / "model.json", lock)
    print("P3-09", lock["model_version"], json.dumps(comparison))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["train", "validate"])
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    (train if args.step == "train" else validate)(args.out)
