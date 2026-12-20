"""Reconcile the frozen W08 evidence without opening models or repeating inference."""
import csv
import json
from pathlib import Path

import numpy as np

from backend import llm, systemone
from backend.decisions import ACTIONS
from models import baseline, cases, comparison, holdout, routing, scoring
from models.split import digest
from models.systemone import load_calibration
from replay.commands import boost
from sim.authorization import checks

ROOT = Path("docs/phase4")


def read(path):
    with path.open() as file:
        return list(csv.DictReader(file))


def test_s5_records(tmp_path):
    folder = ROOT / "s5"
    baseline.write_csv(tmp_path / "authorization.csv", checks())
    assert read(tmp_path / "authorization.csv") == read(folder / "authorization.csv")
    saved = [json.loads(line) for line in (folder / "advice.jsonl").read_text().splitlines()]
    rows = read(folder / "transitions.csv")
    assert [r["reason"] for r in rows] == ["unavailable", "timeout", "invalid_format", "BOOST", "offline"]
    for entry, row in zip(saved, rows, strict=True):
        r = entry["record"]
        assert entry["advice_id"] == row["advice_id"]
        assert r["published"] is False and row["queried_during_inference"] == "True"
        assert r["seq"] == int(row["received_seq"])-1
        assert r["final"] == ("BOOST" if row["probe"] == "high" else "REVIEW")
        for k in ("cycle_id", "device_id", "run_id", "seq", "status", "reason", "final"):
            assert str(r[k]) == row[k]
    assert saved[-1]["record"]["input"]["online"] and not saved[-1]["record"]["current"]["online"]
    timeline = read(folder / "command_timeline.csv")
    assert len(timeline) == 8 and sum(r["actual"] == "apply" for r in timeline) == 1
    assert {r["restore_ms"] for r in timeline} == {"93200"}
    policy = read(folder / "command_policy.csv")
    assert len(policy) == 12 and all(r["passed"] == "True" for r in policy + timeline)
    tracking = read(folder / "command_tracking.csv")
    assert len(tracking) == 6 and all(r["passed"] == "True" for r in tracking)
    late = next(r for r in tracking if r["case"] == "late")
    assert (late["timeout_ms"], late["ack_ms"], late["final_status"]) == ("4000", "4500", "unconfirmed")


def test_a_recalculate_from_saved_predictions():
    folder = ROOT / "a"
    rows = read(folder / "A_predictions.csv")
    summary = json.loads((folder / "summary.json").read_text())
    run = json.loads((folder / "run.json").read_text())
    for name, sha in run["sha256"].items():
        if not name.startswith("artifacts/"):
            assert digest(Path(name)) == sha
    assert [r["cycle_id"] for r in rows] == [
        r["cycle_id"] for r in read(holdout.experiment.SPLIT) if r["split"] == "test"]
    assert len(rows) == summary["rows"] == 435
    assert [int(r["cycle_id"]) for r in rows if r["error"] == "True"] == summary["errors"] == [511, 515]
    for row in rows:
        p = [float(row["p"+str(i)]) for i in range(3)]
        assert np.isclose(sum(p), 1) and p.index(max(p)) == int(row["prediction"])
        assert (row["label"] != row["prediction"]) == (row["error"] == "True")
    labels, flags, baseline_pred, rf = (np.array([int(r[k]) for r in rows])
                                         for k in ("label", "stability_flag", "majority", "prediction"))
    assert holdout.report(labels, rf, flags) == summary["forest"]
    assert holdout.report(labels, baseline_pred, flags) == summary["majority"]
    assert holdout.eligible(summary["s2"], summary["majority"], summary["forest"]) == summary["eligible"]
    parity = read(folder / "A_firmware.csv")
    assert len(parity) == 30 and all(r["reference"] == r["qemu"] == r["board"] for r in parity)
    assert all(v["compared"] == 720 and v["failed"] == 0 for v in summary["firmware"].values())


def test_b_rescore_recorded_choices(tmp_path):
    folder = ROOT / "b"
    run = json.loads((folder / "run.json").read_text())
    for name, sha in run["sha256"].items():
        assert digest(Path(name)) == sha
    calibration = load_calibration("d3-mini", "zh-text")
    inputs = cases._inputs("holdout")
    answers = cases._answers("holdout")
    key = {k: answers[k]["expected"] for k in inputs}
    assert run["order"] == list(key)
    attempts = {s: {n: {} for n in comparison.ROUNDS} for s in comparison.STRATEGIES}
    for row in read(folder / "B_decisions.csv"):
        strategy, n, k = row["strategy"], int(row["attempt"]), row["case_id"]
        obs, elapsed = inputs[k], float(row["elapsed_ms"])
        first = gen = budget = None
        if strategy in ("SystemOne", "Hybrid"):
            p = {a: float(row["p_"+a]) for a in ACTIONS}
            first = systemone.Suggestion(row["first_raw"], p, float(row["first_ms"]), None, calibration)
            assert first.raw == max(p, key=p.get) and np.isclose(sum(p.values()), 1)
        if strategy == "LLM" or (strategy == "Hybrid" and first.low_probability):
            gen = llm.Generation(row["llm_raw"], float(row["llm_ms"]), None)
            budget = json.loads(row["llm_budget_ms"])
            assert 0 < budget <= scoring.TIMEOUT_MS - (first.elapsed_ms if first else 0)
        trace = routing.Trace(row["route"], elapsed, first, gen, budget)
        if strategy == "rules":
            decision = scoring.decide(obs.state, row["raw"], elapsed, baseline.WINDOW,
                                      json.loads(boost(cmd_id=k)))
        else:
            decision = trace.decide(obs, k)
        record = dict(**trace.record(), **{f: row[f] for f in ("rule_reason", "matches", "conflict")})
        assert k not in attempts[strategy][n]
        attempts[strategy][n][k] = (decision, record)
    memory = [{k: v if k == "strategy" else int(v) for k, v in r.items()}
              for r in read(folder / "memory.csv")]
    rows, summary = comparison.score(attempts, memory, key)
    baseline.write_csv(tmp_path / "B_decisions.csv", rows)
    assert len(rows) == 720 and read(tmp_path / "B_decisions.csv") == read(folder / "B_decisions.csv")
    assert summary == json.loads((folder / "summary.json").read_text())["groups"]
    assert comparison.select(summary) == "SystemOne"


def test_c_reconcile_nine_real_time_trials():
    from zipfile import ZipFile
    from sim.verify_traffic import verify

    folder = ROOT / "c"
    meta = json.loads((folder / "run.json").read_text())
    assert meta["simulator"] == digest(Path("sim/traffic.py"))
    assert meta["compose"] == digest(Path("infra/compose.traffic.yaml"))
    a = json.loads((ROOT / "a/run.json").read_text())
    assert a["archive"] == meta["archive"]
    assert {meta["board"], meta["qemu"]} == {
        value for name, value in a["sha256"].items() if name.startswith("artifacts/")}
    sizes = read(folder / "C_sizes.csv")
    assert [int(r["cycle_id"]) for r in sizes] == list(range(1, 11))
    assert all(int(r["raw_bytes"]) == 74880 and int(r["feature_bytes"]) == 96 and
               r["passed"] == "True" and float(r["ratio"]) == 780 for r in sizes)
    with ZipFile(folder / "C_logs.zip") as archive:
        report = verify(folder, archive)
    assert report["selected"] == "dynamic"
    rows = read(folder / "C_traffic.csv")
    for r in rows:
        assert r["lost"] == r["duplicates"] == "0"
        assert r["cycle_count"] == "10" and r["status_count"] == "60"
        assert int(r["telemetry_count"]) == {"fixed1": 600, "fixed5": 120, "dynamic": 192}[r["mode"]]
        assert all(float(r["wait_" + i + "_ms"]) > 0 for i in ("2", "5", "8"))
        assert (r["cmd_count"], r["ack_count"]) == (("3", "6") if r["mode"] == "dynamic" else ("0", "0"))


def test_s6_locked_selection_and_manual_fallback():
    a, b, c = (json.loads((ROOT / name / "summary.json").read_text()) for name in "abc")
    assert a["model"] == json.loads(Path("models/locked.json").read_text())["model_version"]
    assert a["eligible"] and not a["automatic_publication"]
    assert b["selected"] == comparison.select(b["groups"]) == "SystemOne" and not b["published"]
    assert c["selected"] == "dynamic"
    assert {r["final"] for r in read(ROOT / "s5/transitions.csv") if r["reason"] != "BOOST"} == {"REVIEW"}
