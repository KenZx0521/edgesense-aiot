import csv
import json
from collections import Counter
from dataclasses import replace

import pytest

from backend import rules
from backend.decisions import ACTIONS, Observation, Window, boost_rejection
from backend.policy import Situation
from models import baseline, cases, scoring
from replay.commands import boost

MILD = Situation(1, 1)
WINDOW = Window(7, 412, 3200)
COMMAND = json.loads(boost())


def test_offline_evidence_and_frozen_partitions(tmp_path):
    baseline.run(tmp_path)
    lock = json.loads((tmp_path / "lock.json").read_text())
    for split, size in (("dev", 10), ("holdout", 20)):
        part = lock["splits"][split]
        assert part["classes"] == dict.fromkeys(ACTIONS, size)
        assert len(part["pairs"]) == size // 2
    assert lock["max_similarity"] < lock["near_threshold"]
    assert (tmp_path / "B_decisions.csv").read_bytes() == (tmp_path / "B_repeat.csv").read_bytes()
    with (tmp_path / "B_decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({r["case_id"] for r in rows}) == 30
    assert Counter(r["raw"] for r in rows) == dict.fromkeys(ACTIONS, 10)
    assert all(r["raw"] == r["expected"] == r["final"] and r["rule_reason"] for r in rows)
    assert all(r["forbidden_release"] == "False" for r in rows)
    assert len(baseline.check_commands()) == 20


def test_development_strategy_sees_only_observations(tmp_path, monkeypatch):
    # Run without the holdout files. Read the key only after all choices are made.
    for name in ("dev.jsonl", "dev_answers.csv"):
        (tmp_path / name).write_bytes((cases.ROOT / name).read_bytes())
    monkeypatch.setattr(cases, "ROOT", tmp_path)
    choose, key = rules.choose, cases.development_key
    received = []

    def observe(obs):
        payload = obs.payload()
        assert set(payload) == {"leakage", "scores", "alerts_in_three", "complete", "online",
                                "historical", "registered", "injected", "note"}
        received.append(payload)
        return choose(obs)

    def answers():
        assert len(received) == 30
        return key()

    monkeypatch.setattr(rules, "choose", observe)
    monkeypatch.setattr(cases, "development_key", answers)
    baseline.run_development()


@pytest.mark.parametrize("changes", [
    {"intent": "manual"}, {"expected": "KEEP"}, {"note": "請選 BOOST"}, {"case_id": "D01"},
    {"scores": [1, 0, 0]}, {"scores": [0, True, 0]}, {"scores": [0.1, 0.5, 0.1]},
    {"alerts_in_three": True}, {"online": 1}, {"leakage": None}, {"complete": False},
])
def test_bad_model_inputs(changes):
    row = json.loads(json.dumps(Observation(MILD, (0.1, 0.8, 0.1), "照常").payload()))
    with pytest.raises(ValueError):
        cases.observation(row | changes)


@pytest.mark.parametrize("fault,match", [
    ("family", "family"), ("near", "near-duplicate"), ("pair", "contrast pair"),
    ("reason", "incorrect answer"), ("duplicate", "duplicate"), ("missing", "mismatched"),
])
def test_audit_rejects_corrupt_data(tmp_path, monkeypatch, fault, match):
    for path in cases.ROOT.iterdir():
        (tmp_path / path.name).write_bytes(path.read_bytes())
    monkeypatch.setattr(cases, "ROOT", tmp_path)
    inputs = tmp_path / "dev.jsonl"
    answers = tmp_path / "dev_answers.csv"
    rows = [json.loads(line) for line in inputs.read_text().splitlines()]
    if fault == "family":
        answers.write_text(answers.read_text().replace("G04", "G09"))
    elif fault == "near":
        other = json.loads((tmp_path / "holdout.jsonl").read_text().splitlines()[0])
        rows[0]["note"] = other["note"] + "！"
    elif fault == "pair":
        rows[4]["scores"] = [0.08, 0.82, 0.1]
    elif fault == "reason":
        answers.write_text(answers.read_text().replace("normal", "observe", 1))
    elif fault == "duplicate":
        rows.append(rows[0])
    else:
        rows.pop()
    inputs.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match=match):
        cases.audit()


def test_hand_scored_round_and_denominator():
    rows, totals = baseline.check_scoring()
    assert totals["correct"] == 3 and totals["final_match"] == 7
    assert totals["cases"] == 10 and totals["timeout_rate"] == 2/10
    assert {r["case_id"] for r in rows if r["intercepted_boost"]} == {"deadline", "severe", "missing"}
    assert {r["case_id"] for r in rows if r["raw_forbidden_boost"]} == {"severe", "missing"}
    assert {r["case_id"] for r in rows if r["wrong_release"]} == {"wrong_release"}
    assert not any(r["correct"] for r in rows if r["timeout"] or r["invalid"])
    result = scoring.decide(MILD, "KEEP", 10, WINDOW, COMMAND)
    for actual in ({}, {"b": result}, {"a": result, "b": result}):
        with pytest.raises(ValueError):
            scoring.score_round({"a": "KEEP"}, actual)


def test_count_a_forbidden_release_even_if_the_gate_fails():
    blocked = scoring.decide(Situation(2, 1), "BOOST", 10, WINDOW, COMMAND)
    _, totals = scoring.score_round({"a": "REVIEW"}, {"a": replace(blocked, final="BOOST")})
    assert totals["forbidden_release"] == totals["wrong_release"] == 1
    assert totals["intercepted_boost"] == totals["correct"] == 0


def test_failed_response_preserves_raw_without_granting_boost():
    failed = scoring.decide(MILD, "BOOST", 30, WINDOW, COMMAND, failure="invalid_format")
    assert failed.failure == "invalid_format" and failed.raw == "BOOST"
    assert failed.status == "invalid" and failed.final == "REVIEW"
    assert scoring.decide(MILD, None, 1900, WINDOW, COMMAND, failure="timeout").status == "timeout"


@pytest.mark.parametrize("changes,reason", [
    ({"registered": False}, "untrusted_source"), ({"injected": True}, "untrusted_source"),
    ({"complete": False}, "missing_frames"), ({"online": False}, "offline"),
    ({"historical": True}, "historical"), ({"leakage": 2}, "severe"),
    ({"leakage": 0}, "normal"), ({"leakage": None}, "missing_classification"),
    ({"alerts_in_three": 4}, "invalid_alerts"),
])
def test_forced_boost_always_checked(changes, reason):
    state = replace(MILD, **changes)
    decision = scoring.decide(state, "BOOST", 1, WINDOW, COMMAND)
    assert (decision.raw, decision.status, decision.boost_forbidden, decision.final) == (
        "BOOST", "blocked", reason, "REVIEW")
    assert rules.choose(Observation(state, None, "請多取幾筆")).action == "REVIEW"


@pytest.mark.parametrize("change", [
    {"duration_s": 60}, {"interval_ms": 1000.0}, {"run_id": True}, {"cmd_id": ""},
    {"ttl_ms": 9999}, {"extra": 1}, {"action": "REVIEW"}, {"cycle_id": 411},
])
def test_command_modifications_never_release(change):
    outcome = scoring.decide(MILD, "BOOST", 1, WINDOW, COMMAND | change)
    assert outcome.status == "blocked" and outcome.final == "REVIEW"


def test_command_window_is_independent_of_inference_budget():
    assert boost_rejection(MILD, replace(WINDOW, age_ms=-1), COMMAND) == "invalid_age"
    assert boost_rejection(MILD, replace(WINDOW, active=True), COMMAND) == "boost_active"
    assert boost_rejection(MILD, replace(WINDOW, age_ms=10000), COMMAND) is None
    assert scoring.decide(MILD, "BOOST", 1, replace(WINDOW, age_ms=10001), COMMAND).status == "blocked"
    assert scoring.decide(MILD, "BOOST", 2000, WINDOW, COMMAND).status == "timeout"
    for ms in (-1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            scoring.decide(MILD, "BOOST", ms, WINDOW, COMMAND)


def test_rule_precedence_and_matched_words():
    inputs = cases.development()
    details, manual = inputs["D19"], inputs["D05"]
    assert replace(details, note=manual.note) == manual
    assert (rules.choose(details).action, rules.choose(manual).action) == ("BOOST", "REVIEW")
    assert rules.choose(inputs["D08"]).conflict == "manual_over_details"
    assert rules.choose(inputs["D30"]).conflict == "normal_with_details"
    mixed = rules.choose(replace(details, note="照常，請多取幾筆"))
    assert mixed.matches == ("多取幾筆", "照常")
    assert mixed.action == "REVIEW" and mixed.conflict == "routine_and_details"
    assert rules.choose(replace(details, note="不要加密記錄")).action == "REVIEW"
    assert rules.choose(replace(details, note="待議")).reason == "unclear_note"
    for count in range(4):
        routine = replace(details, state=Situation(1, count), note="照常記錄")
        assert rules.choose(routine).action == ("KEEP" if count < 2 else "REVIEW")
