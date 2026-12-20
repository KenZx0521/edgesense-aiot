"""Reconcile P4-10's nine raw transcripts and archive only the measured messages."""
import argparse
import csv
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from replay.commands import boost
from .traffic import MARKS, MODES, SECOND, adoption, analyze


def verify_trial(lines, mode, n, common):
    tx, rx, marks, commands, acks = [], [], {}, {}, {}
    start = end = None
    for line in lines:
        event, ns, *args = json.loads(line)
        if event == "start":
            run, recorded = args
            if start is not None or recorded != mode:
                raise ValueError("unexpected start")
            start = ns
        elif event == "end":
            if end is not None:
                raise ValueError("duplicate end")
            end = ns
        elif event == "mark":
            [cycle] = args
            if cycle in marks or ns < start + cycle*60*SECOND:
                raise ValueError("duplicate or early event")
            marks[cycle] = ns
        elif event in ("tx", "rx"):
            kind, raw = args
            if event == "rx":
                rx.append((kind, raw.encode(), ns))
                continue
            tx.append((kind, raw.encode(), ns))
            body = json.loads(raw)
            if kind == "cmd":
                cycle = body["cycle_id"]
                expected = boost(cmd_id=f"c2-{run}-{cycle}", run_id=run, cycle_id=cycle)
                if (mode != "dynamic" or cycle not in marks or ns <= marks[cycle]
                        or cycle in commands or json.loads(expected) != body):
                    raise ValueError("unexpected BOOST")
                commands[cycle] = body["cmd_id"]
            elif kind == "ack":
                key = body["cmd_id"], body["status"]
                if key in acks or body["run_id"] != run or body["interval_ms"] != {
                        "applied": 1000, "restored": 5000}[body["status"]]:
                    raise ValueError("incorrect ACK")
                acks[key] = body["uptime_ms"]
            elif kind in ("cycle", "telemetry"):
                field = "features" if kind == "cycle" else "means"
                key = kind, body["uptime_ms"]
                if common.setdefault(key, body[field]) != body[field] or body["run_id"] != run:
                    raise ValueError("changed input")
        else:
            raise ValueError("unknown event")
    if start is None or end is None or end-start < 600*SECOND:
        raise ValueError("not a complete real-time trial")
    if tuple(commands) != (MARKS if mode == "dynamic" else ()) or len(acks) != 2 * len(commands):
        raise ValueError("command/ACK count")
    for key in commands.values():
        if acks[key, "restored"] - acks[key, "applied"] < 30000:
            raise ValueError("shortened BOOST")
    return analyze(mode, n, run, tx, rx, marks, SECOND, (end-start)/1e9)


def verify(folder, archive):
    run = json.loads((folder / "run.json").read_text())
    if run["smoke"] or run["ns_per_tick"] != SECOND or run["events"] != list(MARKS):
        raise ValueError("not a formal C2 run")
    common, rows = {}, []
    for n in (1, 2, 3):
        for mode in MODES:
            with archive.open(f"{n}-{mode}.jsonl") as lines:
                rows.append(verify_trial(lines, mode, n, common))
    with (folder / "C_traffic.csv").open() as table:
        actual = list(csv.DictReader(table))
    if (len({r["run_id"] for r in rows}) != 9 or len(common) != 610 or
            actual != [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]):
        raise ValueError("wire traces disagree with C_traffic.csv")
    summary = adoption(rows)
    if summary != json.loads((folder / "summary.json").read_text()):
        raise ValueError("wrong selection")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    path = args.folder / "C_logs.zip"
    if args.pack:
        with ZipFile(path, "x", compression=ZIP_DEFLATED) as archive:
            for n in (1, 2, 3):
                for mode in MODES:
                    name = f"{n}-{mode}.jsonl"
                    archive.write(args.folder / name, name)
    with ZipFile(path) as archive:
        print(verify(args.folder, archive))
