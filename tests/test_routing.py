import csv
import json
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from backend import llm, systemone
from backend.decisions import ACTIONS, Observation
from backend.policy import Situation
from models import cases, routing
from models import systemone as experiment
from scripts.check_models import COMPARISON, DIGESTS

OBS = Observation(Situation(1, 1), (0.01, 0.98, 0.01), "測試交班")
CONFIG = experiment.load_calibration("d3-mini", "zh-text")


def first(p=0.49):
    action = dict(type="choice", choice="BOOST", probabilities=dict(KEEP=0.1, BOOST=p, REVIEW=0.9 - p))
    return dict(model="d3-mini", answers=dict(action=action))


def generated(text="KEEP"):
    return dict(model=COMPARISON, done=True, done_reason="stop", response=text)


def simulate(monkeypatch, replies, *, strategy="Hybrid", obs=OBS, config=CONFIG):
    calls = []
    now = 0

    def request(port, path, payload, *, timeout_ms):
        nonlocal now
        ms, response = replies[len(calls)]
        calls.append((path, timeout_ms))
        now += round(ms * 1_000_000)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(time, "monotonic_ns", lambda: now)
    monkeypatch.setattr(systemone, "request", request)
    trace = routing.infer(obs, strategy, config)
    assert len(calls) == len(replies)
    return trace, trace.decide(obs, "test"), calls


@pytest.mark.parametrize("reply,ms,status,failure", [
    (first(0.85), 10, "ok", None), (first(0.5), 1999.99, "ok", None),
    (first(0.5), 2000, "timeout", "timeout"), (first(), 2000, "timeout", "timeout"),
    (first(0.35), 10, "invalid", "invalid_format"),  # BOOST isn't the maximum.
    (first() | {"model": "other"}, 10, "invalid", "invalid_format"),
    (ConnectionError(), 10, "invalid", "unavailable"),
    (subprocess.TimeoutExpired("curl", 2), 10, "timeout", "timeout"),
])
def test_no_escalation_on_confident_or_failed_first(monkeypatch, reply, ms, status, failure):
    trace, d, calls = simulate(monkeypatch, [(ms, reply)])
    assert calls == [("/v1/systemone", 2000)]
    assert trace.record()["llm_calls"] == 0 and trace.first.calibration == CONFIG
    assert (d.status, d.failure, d.final) == (status, failure, "BOOST" if status == "ok" else "REVIEW")


def test_routing_uses_decision_probabilities_and_preserves_raw(monkeypatch):
    trace, d, _ = simulate(monkeypatch, [(1, first())], config=systemone.Calibration(0.5, 0.5))
    record = trace.record()
    assert record["p_BOOST"] == 0.49 and record["decision_p_BOOST"] > 0.5
    assert trace.route == "confident" and d.final == "BOOST"


@pytest.mark.parametrize("ms,reply,status,failure,final", [
    (749.99, generated(" KEEP\n"), "ok", None, "KEEP"),
    (750, generated("BOOST"), "timeout", "timeout", "REVIEW"),
    (850, generated("KEEP"), "timeout", "timeout", "REVIEW"),
    (10, generated("BOOST KEEP"), "invalid", "invalid_format", "REVIEW"),
    (10, ConnectionError(), "invalid", "unavailable", "REVIEW"),
    (10, TimeoutError(), "timeout", "timeout", "REVIEW"),
])
def test_single_second_attempt_shares_deadline(monkeypatch, ms, reply, status, failure, final):
    trace, d, calls = simulate(monkeypatch, [(1250, first()), (ms, reply)])
    assert calls == [("/v1/systemone", 2000), ("/api/generate", 750)]
    assert trace.first.raw == "BOOST" and trace.route == "low_confidence"
    assert d.elapsed_ms == pytest.approx(1250 + ms)
    assert (d.status, d.failure, d.final) == (status, failure, final)
    if failure and ms < 750:
        assert d.raw is None


def test_deadline_expires_during_handoff(monkeypatch):
    times = iter([0, 0, 1_999_900_000, 2_000_000_000, 2_000_000_000])
    monkeypatch.setattr(time, "monotonic_ns", lambda: next(times))
    monkeypatch.setattr(systemone, "request", lambda *a, **kw: first())
    trace = routing.infer(OBS, "Hybrid", CONFIG)
    assert trace.route == "deadline" and trace.generation is None
    assert trace.decide(OBS, "test").status == "timeout"


@pytest.mark.parametrize("changes", [
    {"response": s} for s in ("", None, 1, ["KEEP"], "boost", "BOOST.", "請選 BOOST", '"KEEP"')
] + [{"done": 1}, {"done": False}, {"done_reason": "length"}, {"model": "wrong"}, {"error": ""}])
def test_direct_requires_one_complete_action(monkeypatch, changes):
    trace, d, calls = simulate(monkeypatch, [(5, generated() | changes)], strategy="LLM")
    assert calls == [("/api/generate", 2000)] and trace.first is None
    assert (d.raw, d.failure, d.final) == (None, "invalid_format", "REVIEW")


def test_direct_late_answer_cannot_score(monkeypatch):
    _, d, _ = simulate(monkeypatch, [(2000, generated("BOOST"))], strategy="LLM")
    assert (d.raw, d.status, d.final) == ("BOOST", "timeout", "REVIEW")


@pytest.mark.parametrize("strategy,replies", [
    ("LLM", [(1, generated("BOOST"))]),
    ("Hybrid", [(1, first(0.5))]),
    ("Hybrid", [(1, first()), (1, generated("BOOST"))]),
])
def test_all_paths_require_authorization(monkeypatch, strategy, replies):
    obs = replace(OBS, state=Situation(1, 1, online=False))
    _, d, _ = simulate(monkeypatch, replies, strategy=strategy, obs=obs)
    assert (d.raw, d.status, d.boost_forbidden, d.final) == ("BOOST", "blocked", "offline", "REVIEW")


def test_wrong_qwen_digest_stops_before_inference(monkeypatch, tmp_path):
    monkeypatch.setattr(experiment, "identity", lambda *args: ("d3-mini", {}))

    def request(port, path, **kwargs):
        assert path == "/api/tags"
        return dict(models=[dict(name=COMPARISON, digest="wrong")])

    monkeypatch.setattr(systemone, "request", request)
    with pytest.raises(ValueError, match="unexpected digest"):
        routing.run(tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_recorded_first_stage_matches_same_machine_system_one():
    with Path("docs/phase4-routing.csv").open() as file:
        hybrid = [r for r in csv.DictReader(file) if r["strategy"] == "Hybrid"]
    with Path("docs/phase4-routing-systemone.csv").open() as file:
        for row, first_stage in zip(hybrid, csv.DictReader(file), strict=True):
            assert row["first_raw"] == first_stage["raw"]
            for key in ("case_id", "low_probability", "top_probability"):
                assert row[key] == first_stage[key]
            for action in ACTIONS:
                assert row["p_" + action] == first_stage["p_" + action]
                assert row["decision_p_" + action] == first_stage["decision_p_" + action]
            if row["llm_calls"] == "1":
                assert 0 < float(row["llm_budget_ms"]) <= 2000 - float(row["first_ms"])
                assert float(row["elapsed_ms"]) >= float(row["first_ms"]) + float(row["llm_ms"])


def test_development_replays_recorded_routes_without_labels_or_holdout(monkeypatch, tmp_path):
    for name in ("dev.jsonl", "dev_answers.csv"):
        (tmp_path / name).write_bytes((cases.ROOT / name).read_bytes())
    monkeypatch.setattr(cases, "ROOT", tmp_path)
    with Path("docs/phase4-routing.csv").open() as file:
        rows = list(csv.DictReader(file))
    settings = json.loads(Path("docs/phase4-routing-run.json").read_text())
    assert settings["llm"]["digest"] == DIGESTS[COMPARISON]
    assert settings["llm"]["options"] == llm.OPTIONS and settings["llm"]["prompt"] == llm.VERSION
    assert settings["systemone"]["calibration_sha256"] == experiment.CALIBRATION_SHA256
    inputs = cases.development()
    assert len(inputs) == 30
    assert [(r["strategy"], r["case_id"]) for r in rows] == [
        (s, key) for s in routing.STRATEGIES for key in inputs]
    requests = [("/v1/systemone", experiment.WARMUP, first()),
                ("/api/generate", experiment.WARMUP, generated())]
    for row in rows:
        obs = inputs[row["case_id"]]
        if row["strategy"] == "Hybrid":
            action = dict(type="choice", choice=row["first_raw"],
                          probabilities={a: float(row["p_" + a]) for a in ACTIONS})
            requests.append(("/v1/systemone", obs, dict(model="d3-mini", answers=dict(action=action))))
        if row["llm_calls"] == "1":
            requests.append(("/api/generate", obs, generated(row["llm_raw"])))

    def request(port, path, payload, *, timeout_ms):
        expected_path, obs, response = requests.pop(0)
        assert path == expected_path
        state = systemone.describe(obs)
        if path == "/api/generate":
            assert port == 11434
            assert payload == dict(model=COMPARISON, prompt=state, stream=False,
                                   system=settings["llm"]["instructions"], options=llm.OPTIONS)
        else:
            assert port == 11436
            assert payload == dict(model="d3-mini", state=state, questions={"action": systemone.QUESTION})
        return response

    key = cases.development_key

    def answers():
        assert not requests
        return key()

    monkeypatch.setattr(cases, "development_key", answers)
    monkeypatch.setattr(systemone, "request", request)
    monkeypatch.setattr(experiment, "identity", lambda *a: ("d3-mini", {}))
    monkeypatch.setattr(experiment, "ollama_identity", lambda *a: {})
    out = tmp_path / "out"
    routing.run(out)
    with (out / "B_decisions.csv").open() as file:
        for actual, expected in zip(csv.DictReader(file), rows, strict=True):
            for field in expected:
                if not field.endswith("_ms"):
                    assert actual[field] == expected[field]
    summary = json.loads((out / "summary.json").read_text())
    for name, correct, calls, wrong in (("LLM", 12, 30, 3), ("Hybrid", 27, 1, 0)):
        result = summary[name]
        assert result["cases"] == 30 and result["forbidden_release"] == 0
        assert (result["correct"], result["llm_calls"], result["wrong_release"]) == (correct, calls, wrong)
