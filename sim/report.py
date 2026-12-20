"""Reconcile S4 keys and timings from immutable CSV exports, without a live DB."""
import csv
import json
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path

import numpy as np

SIZES = (1, 10, 50, 100)


def rows(path):
    with path.open() as file:
        yield from csv.DictReader(file)


def key(row):
    return row["device_id"], int(row["run_id"]), int(row["seq"])


def distribution(values):
    if not values:
        return None
    p50, p95, maximum = np.percentile(values, [50, 95, 100])
    return dict(n=len(values), p50=float(p50), p95=float(p95), maximum=float(maximum))


def compare(expected, actual):
    counts = Counter(actual)
    return {"missing": sorted(expected - counts.keys()), "extra": sorted(counts.keys() - expected),
            "duplicates": sorted(k for k, n in counts.items() if n > 1)}


def validate_plan(planned, sent, size, seconds, run):
    expected = {(f"sim-{d:03}", run, seq) for d in range(1, size+1)
                for seq in range(1, seconds+1)}
    marked = [(key(r), int(r["resend"])) for r in planned]
    if marked != [(key(r), int(r["resend"])) for r in sent]:
        raise ValueError("sent list differs from plan")
    seen = set()
    duplicates = []
    for k, flag in marked:
        if flag not in (0, 1) or flag != int(k in seen):
            raise ValueError(f"invalid repeat marking: {k}")
        if flag:
            duplicates.append(k)
        seen.add(k)
    if seen != expected or len(duplicates) != (seconds if size == 100 else 0):
        raise ValueError("unexpected device, sequence or resend count")
    return expected, duplicates


def reconcile(out, receipts, seconds):
    timing = json.loads((out / "timing.json").read_text())
    run, size = timing["run"], int(out.name)
    sent = list(rows(out / "sent.csv"))
    expected, repeats = validate_plan(rows(out / "plan.csv"), sent, size, seconds, run)
    stored = [key(row) for row in rows(out / "stored.csv")]
    diff = compare(expected, stored)
    pending = defaultdict(deque)
    for row in sent:
        pending[key(row)].append(int(row["monotonic_ns"]))
    end_to_end, writes, unexpected = [], [], []
    inserted = []
    deliveries = Counter()
    with (out / "latency.csv").open("w") as file:
        writer = csv.writer(file)
        writer.writerow(["device_id", "run_id", "seq", "inserted", "send_commit_ms", "ingest_ms"])
        for device, batch, seq, start, end, new in receipts:
            k = (device, int(batch), int(seq))
            deliveries[device] += 1
            if not pending[k]:
                unexpected.append(k)
                continue
            sent_ns = pending[k].popleft()
            if not sent_ns <= int(start) <= int(end):
                raise ValueError("invalid monotonic timeline")
            elapsed = (int(end) - sent_ns) / 1e6
            write = (int(end) - int(start)) / 1e6
            writer.writerow([*k, new, elapsed, write])
            if int(new):
                inserted.append(k)
                end_to_end.append(elapsed)
                writes.append(write)
    missing_receipts = [k for k, q in pending.items() for _ in q]
    host = list(rows(out / "host.csv"))
    cpu = [float(r["cpu_percent"]) for r in host]
    memory = [float(r["used_mib"]) for r in host]
    actual = Counter(d for d, _, _ in stored)
    per_device = {}
    for device in sorted({k[0] for k in expected} | set(actual) | set(deliveries)):
        per_device[device] = dict(received=deliveries[device], stored=actual[device],
                                  **{k: [seq for d, _, seq in keys if d == device]
                                     for k, keys in diff.items()})
    (out / "devices.json").write_text(json.dumps(per_device, indent=2) + "\n")
    lag = [float(r["lag_ms"]) for r in sent]
    valid = (timing["devices"] == size and timing["seconds"] == seconds
             and timing["elapsed"] >= seconds and len(host) == seconds
             and all(0 <= v < 1000 for v in lag)
             and not any(diff.values()) and not unexpected and not missing_receipts
             and Counter(inserted) == Counter(stored))
    result = dict(passed=valid, run=run, devices=size, seconds=seconds, elapsed=timing["elapsed"],
                  unique=len(expected), sends=len(sent), resends=len(repeats), stored=len(stored),
                  received=len(receipts), received_per_second=len(receipts)/seconds,
                  loss_rate=len(diff["missing"])/len(expected), **diff,
                  missing_receipts=missing_receipts, extra_receipts=unexpected,
                  send_commit_ms=distribution(end_to_end), ingest_ms=distribution(writes),
                  send_lag_ms=distribution(lag), cpu_mean=sum(cpu)/len(cpu), cpu_max=max(cpu),
                  used_mib_mean=sum(memory)/len(memory), used_mib_max=max(memory))
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def report(root, seconds=600):
    if not all((root / str(n) / "stored.csv").exists() for n in SIZES):
        raise ValueError("missing trials")
    receipts = defaultdict(list)
    with (root.parent.parent / "receipts.csv").open() as file:
        for row in csv.reader(file):
            receipts[int(row[1])].append(row)
    results = []
    for size in SIZES:
        out = root / str(size)
        run = json.loads((out / "timing.json").read_text())["run"]
        result = reconcile(out, receipts[run], seconds)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    (root / "report.json").write_text(json.dumps(results, indent=2) + "\n")
    if len({r["run"] for r in results}) != 4 or not all(r["passed"] for r in results):
        raise ValueError("reconciliation failed")
    print("S4 PASS" if seconds == 600 else "smoke PASS (not S4)")


if __name__ == "__main__":
    report(Path(sys.argv[1]), 3 if "--smoke" in sys.argv else 600)
