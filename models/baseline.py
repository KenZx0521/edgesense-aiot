"""Reproduce P4-01 through P4-03 with offline fixtures and a fixed clock."""
import csv
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

from backend import policy, rules
from backend.decisions import Window, boost_rejection
from replay import commands
from . import cases, scoring

LOCK = cases.ROOT / "lock.json"
VECTORS = Path("tests/vectors/phase4-scoring.json")
WINDOW = Window(7, 412, 3200)


def manifest():
    files = [cases.ROOT / (p + suffix) for p in ("dev", "holdout")
             for suffix in (".jsonl", "_answers.csv")]
    files += [Path(name) for name in (
        "backend/policy.py", "backend/decisions.py", "backend/rules.py", "models/scoring.py",
        "models/cases.py", "models/baseline.py", "replay/commands.py",
    )]
    return dict(dataset="handover-cases-v1", policy=policy.VERSION, rules=rules.VERSION,
                scoring=scoring.VERSION, **cases.audit(),
                sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files + [VECTORS]})


def check_scoring():
    vectors = json.loads(VECTORS.read_text())
    state = policy.Situation(**vectors["default"])
    expected, decisions, checks = {}, {}, {}
    for key, changes, answer, raw, ms, status, forbidden, final, correct in vectors["cases"]:
        expected[key] = answer
        decisions[key] = scoring.decide(replace(state, **changes), raw, ms, WINDOW,
                                        json.loads(commands.boost()))
        checks[key] = (status, forbidden, final, correct)
    rows, totals = scoring.score_round(expected, decisions)
    for row in rows:
        actual = (row["status"], row["boost_forbidden"], row["final"], row["correct"])
        if actual != checks[row["case_id"]]:
            raise ValueError(f"unexpected score: {row}")
    if vectors["version"] != scoring.VERSION or totals != vectors["totals"]:
        raise ValueError(f"unexpected score totals: {totals}")
    return rows, totals


def check_commands():
    rows = []
    for group, tests in (("policy", commands.POLICY), ("timeline", commands.TIMELINE)):
        applied_id = None
        for name, now, payload, expected in tests:
            window = replace(WINDOW, age_ms=now - 60000, applied_id=applied_id)
            command = json.loads(payload)
            reason = boost_rejection(policy.Situation(1, 1), window, command)
            result = "apply" if reason is None else "replay" if reason == "replay" else "reject"
            if result != expected:
                raise ValueError(f"{group}/{name}: {result} != {expected}")
            if group == "timeline" and result == "apply":
                applied_id = command["cmd_id"]
            rows.append(dict(group=group, case=name, age_ms=window.age_ms, expected=expected,
                             result=result, reason=reason))
    return rows


def run_development():
    choices, decisions = {}, {}
    inputs = cases.development()
    for key, obs in inputs.items():
        choice = rules.choose(obs)
        choices[key] = choice
        # Independent snapshots of the P2 valid fixture. Zero is simulated time.
        decisions[key] = scoring.decide(obs.state, choice.action, 0, WINDOW,
                                        json.loads(commands.boost(cmd_id=key)))
    rows, totals = scoring.score_round(cases.development_key(), decisions)
    for row in rows:
        key = row["case_id"]
        choice, state = choices[key], inputs[key].state
        row.update(leakage=state.leakage, alerts_in_three=state.alerts_in_three,
                   rule_version=rules.VERSION, rule_reason=choice.reason,
                   matches="|".join(choice.matches), conflict=choice.conflict)
        if not choice.reason or row["invalid"] or row["forbidden_release"]:
            raise ValueError(f"invalid rule outcome: {row}")
    return rows, totals


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(out):
    lock = manifest()
    if lock != json.loads(LOCK.read_text()):
        raise ValueError("P4 dataset or frozen policy, scoring or rules changed")
    out.mkdir(parents=True, exist_ok=True)
    (out / LOCK.name).write_bytes(LOCK.read_bytes())
    print("P4-01 PASS", lock["dataset"], "30 development / 60 sealed")
    scores, manual = check_scoring()
    checks = check_commands()
    write_csv(out / "scoring.csv", scores)
    write_csv(out / "commands.csv", checks)
    print("P4-02 PASS", scoring.VERSION, len(scores), "scores,", len(checks), "P2 checks")
    first, repeat = run_development(), run_development()
    if first != repeat:
        raise ValueError("rule output changed between runs")
    rows, totals = first
    write_csv(out / "B_decisions.csv", rows)
    write_csv(out / "B_repeat.csv", repeat[0])
    summary = dict(manual=manual, command_checks=len(checks), development=totals,
                   identical_runs=True, simulated_clock=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("P4-03 PASS", rules.VERSION, totals, "identical runs, no publish")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
