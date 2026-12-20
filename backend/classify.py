"""Score complete, registered MQTT cycles separately from the receiver."""
import argparse
import json
import time
from pathlib import Path

import sklearn
from psycopg.types.json import Jsonb

from models.experiment import FIELDS, SPLIT, digest, load_model
from .store import connect

LOCK = Path("models/locked.json")


def classifier(out):
    lock = json.loads(LOCK.read_text())
    if (lock != json.loads((out / "model.json").read_text())
            or lock["fields"] != FIELDS or lock["feature_version"] != 1
            or lock["sklearn"] != sklearn.__version__ or lock["split_sha256"] != digest(SPLIT)):
        raise ValueError("classifier differs from the validated configuration")
    return lock["model_version"], load_model(out, lock["name"], lock["sha256"])


def score_batch(db, version, model):
    # The immutable SQL history is the backlog. Only hold up to 32 rows in memory.
    rows = db.execute("""SELECT c.device_id,c.run_id,c.seq,c.payload FROM cycle_trace c
        WHERE c.skip_reason IS NULL AND NOT EXISTS (
            SELECT FROM predictions p WHERE (p.device_id,p.run_id,p.seq)=(c.device_id,c.run_id,c.seq)
            AND model_version=%s)
        ORDER BY c.received_at LIMIT 32""", (version,)).fetchall()
    if not rows:
        return 0
    scores = model.predict_proba([r["payload"]["features"] for r in rows])
    with db.transaction():
        for row, values in zip(rows, scores, strict=True):
            db.execute("""INSERT INTO predictions(device_id,run_id,seq,model_version,scores,prediction)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (row["device_id"], row["run_id"], row["seq"], version,
                 Jsonb(values.tolist()), int(values.argmax())))
    return len(rows)


def run(out, watch):
    version, model = classifier(out)
    with connect() as db:
        while True:
            n = score_batch(db, version, model)
            if n:
                print(version, n, "cycles")
            elif watch:
                time.sleep(1)
            else:
                break
        rows = db.execute("""SELECT * FROM diagnostics
            ORDER BY device_id,run_id,seq""").fetchall()
        (out / "diagnostics.json").write_text(json.dumps(rows, indent=2, default=str) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    run(args.out, args.watch)
