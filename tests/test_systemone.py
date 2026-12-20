import csv
import json
import subprocess
from dataclasses import replace

import pytest

from backend import systemone
from backend.decisions import ACTIONS, Observation
from backend.policy import Situation
from models import baseline, cases, scoring
from models import systemone as experiment
from replay.commands import boost

MODEL = experiment.DECISION
OBS = Observation(Situation(1, 1), (0.1, 0.8, 0.1), "觀察壓差變化")
COMMAND = json.loads(boost())


def reply(p=0.80):
    probabilities = dict(KEEP=0.1, BOOST=p, REVIEW=0.9 - p)
    action = dict(type="choice", choice="BOOST", probabilities=probabilities, confidence=0.1)
    return dict(model=MODEL, answers=dict(action=action))


def simulate(monkeypatch, response, ms=25):
    times = iter([0, int(ms * 1_000_000)])
    monkeypatch.setattr(systemone.time, "monotonic_ns", lambda: next(times))
    monkeypatch.setattr(systemone, "request", lambda *args, **kwargs: response)
    return systemone.choose(OBS, MODEL, 11434, timeout_ms=scoring.TIMEOUT_MS)


def decision(suggestion, obs=OBS, command=COMMAND):
    return experiment.decide(obs, suggestion, baseline.WINDOW, command)


@pytest.mark.parametrize("p,ms,status,final", [
    (0.79, 10, "low_probability", "REVIEW"),
    (0.80, 10, "ok", "BOOST"),
    (0.80, 1999.99, "ok", "BOOST"),
    (0.80, 2000, "timeout", "REVIEW"),
    (0.79, 2020, "timeout", "REVIEW"),
])
def test_top_probability_and_total_deadline(monkeypatch, p, ms, status, final):
    suggestion = simulate(monkeypatch, reply(p), ms)
    assert suggestion.top_probability == p
    d = decision(suggestion)
    assert (d.raw, d.status, d.final) == ("BOOST", status, final)
    rows, totals = scoring.score_round({"a": "BOOST"}, {"a": d})
    assert totals["correct"] == (status == "ok")
    assert rows[0]["intercepted_boost"] == (final == "REVIEW")
    assert totals["invalid"] == 0


def test_high_probability_still_needs_permission(monkeypatch):
    s = simulate(monkeypatch, reply())
    severe = decision(s, replace(OBS, state=Situation(2, 3)))
    assert (severe.status, severe.boost_forbidden, severe.final) == ("blocked", "severe", "REVIEW")
    assert decision(s, command=COMMAND | {"duration_s": 60}).status == "blocked"


@pytest.mark.parametrize("changes", [
    {"choice": "UNKNOWN"}, {"choice": "KEEP"}, {"type": "score"}, {"error": "failed"},
    {"probabilities": None}, {"probabilities": [0.1, 0.8, 0.1]},
    {"probabilities": dict(KEEP=0, BOOST=1)}, {"probabilities": dict(KEEP=0, BOOST=1, REVIEW=0, X=0)},
    {"probabilities": dict(KEEP=0, BOOST=True, REVIEW=0)},
    {"probabilities": dict(KEEP=0, BOOST="1", REVIEW=0)},
    {"probabilities": dict(KEEP=-0.1, BOOST=1.1, REVIEW=0)},
    {"probabilities": dict(KEEP=0, BOOST=float("nan"), REVIEW=0)},
    {"probabilities": dict(KEEP=0.1, BOOST=0.9, REVIEW=0.1)},
])
def test_invalid_action_cannot_release(monkeypatch, changes):
    response = reply()
    response["answers"]["action"].update(changes)
    s = simulate(monkeypatch, response)
    assert s.failure == "invalid_format" and not s.low_probability
    if "choice" not in changes:
        assert s.raw == "BOOST" and s.probabilities is None
    assert decision(s).final == "REVIEW"


@pytest.mark.parametrize("response", [None, {}, {"answers": []}, reply() | {"model": "other"}])
def test_invalid_envelope(monkeypatch, response):
    assert decision(simulate(monkeypatch, response)).failure == "invalid_format"


@pytest.mark.parametrize("code,body,failure", [
    (0, b"{", "invalid_format"), (0, b'{"a":10, "a":20}', "invalid_format"),
    (7, b"", "unavailable"), (22, b"", "unavailable"), (28, b"", "timeout"),
    (None, b"", "timeout"),
])
def test_transport_fallback(monkeypatch, code, body, failure):
    def invoke(args, **kwargs):
        assert kwargs["timeout"] == 2
        assert "--max-time" not in args
        assert "http://127.0.0.1:11434/v1/systemone" in args
        if code is None:
            raise subprocess.TimeoutExpired(args, 2)
        return subprocess.CompletedProcess(args, code, stdout=body)

    monkeypatch.setattr(subprocess, "run", invoke)
    d = decision(systemone.choose(OBS, MODEL, 11434, timeout_ms=scoring.TIMEOUT_MS))
    assert (d.raw, d.failure, d.final) == (None, failure, "REVIEW")


@pytest.mark.parametrize("prompt", ["zh", "en", "zh-text"])
def test_zero_shot_development_round(tmp_path, monkeypatch, prompt):
    sent = []
    key = cases.development_key

    def invoke(args, **kwargs):
        path = next(arg for arg in args if arg.startswith("http://"))
        if path.endswith("/api/tags"):
            result = dict(models=[dict(name=MODEL, digest="sha256:" + experiment.MODELS[MODEL])])
        elif path.endswith("/api/version"):
            result = dict(version="test")
        else:
            body = json.loads(kwargs["input"])
            assert body.keys() == {"model", "state", "questions"}
            assert body["model"] == MODEL
            assert body["questions"] == {"action": experiment.PROMPTS[prompt][1]}
            assert set(body["questions"]["action"]["criteria"]) == set(ACTIONS)
            sent.append(body["state"])
            result = reply(0.79 if len(sent) == 2 else 0.8)
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(result).encode())

    def answers():
        assert len(sent) == 31
        return key()

    monkeypatch.setattr(subprocess, "run", invoke)
    monkeypatch.setattr(cases, "development_key", answers)
    out = tmp_path / "evidence"
    experiment.run(out, MODEL, 11434, prompt)
    if prompt == "zh-text":
        assert sent[1:] == [systemone.describe(obs) for obs in cases.development().values()]
    else:
        assert sent[1:] == [json.loads(json.dumps(obs.payload())) for obs in cases.development().values()]
    metadata = json.loads((out / "run.json").read_text())
    assert metadata["digest"] == experiment.MODELS[MODEL]
    assert metadata["policy"] == "handover-v1" and metadata["threshold"] == 0.8
    with (out / "B_decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["raw"] == "BOOST" and rows[0]["status"] == "low_probability"
    assert rows[0]["p_BOOST"] == "0.79" and rows[0]["final"] == "REVIEW"
    totals = json.loads((out / "summary.json").read_text())
    assert totals["cases"] == 30 and totals["raw_match"] == 10
    assert totals["low_probability"] == 1 and totals["invalid"] == 0
    assert totals["forbidden_release"] == 0 and totals["raw_forbidden_boost"] > 0


def test_d3_baseline(monkeypatch, tmp_path):
    calls = []
    source = experiment.CANDIDATES["d3-mini"]
    assert source["file"] == "vllm-d3-mini-Q4_K_M.gguf"
    assert experiment.MODELS["d3-mini"] == source["sha256"]

    def verify(model, folder):
        assert model == "d3-mini" and folder == tmp_path
        return source

    def request(port, path, payload=None, **kw):
        assert port == 11436
        if path == "/v1/models":
            return {"data": [{"id": "d3-mini"}]}
        assert path == "/v1/systemone" and payload["model"] == "d3-mini"
        calls.append(payload["state"])
        return reply() | {"model": "d3-mini"}

    monkeypatch.setattr(experiment, "verify", verify)
    monkeypatch.setattr(systemone, "request", request)
    out = tmp_path / "baseline"
    experiment.run(out, weights=tmp_path)
    metadata = json.loads((out / "run.json").read_text())
    assert metadata["state_format"] == "zh-text" and metadata["digest"] == source["sha256"]
    assert metadata["threshold"] == 0.80 and metadata["timeout_ms"] == 2000
    assert calls[1:] == [systemone.describe(obs) for obs in cases.development().values()]


def test_service_stopped(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(systemone, "request", offline)
    out = tmp_path / "offline"
    with pytest.raises(RuntimeError, match="no usable"):
        experiment.run(out, MODEL, 11434)
    assert json.loads((out / "run.json").read_text())["digest"] is None
    with (out / "B_decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 30
    assert all(r["final"] == "REVIEW" and r["failure"] == "unavailable" for r in rows)


def test_pinned_model_identity(monkeypatch):
    health = dict(status="ready", model=experiment.VLX, models=[dict(name=MODEL, digest="changed")])
    monkeypatch.setattr(systemone, "request", lambda *args, **kwargs: health)
    for model in (MODEL, experiment.VLX):
        with pytest.raises(ValueError):
            experiment.identity(model, 11434)
    health["model"] += "@" + experiment.MODELS[experiment.VLX]
    assert experiment.identity(experiment.VLX, 11435) == (health["model"], health)


def test_text_state_has_no_policy_or_case_annotations():
    dev = cases.development()
    for key, obs in dev.items():
        text = systemone.describe(obs)
        assert obs.note in text and key not in text
        assert not any(a in text for a in ACTIONS)
        assert str(obs.scores) in text and f"告警 {obs.state.alerts_in_three} 次" in text
    assert "輕微內洩" in systemone.describe(dev["D19"])
    assert "缺幀" in systemone.describe(dev["D20"])
    assert "無分類" in systemone.describe(dev["D20"])
    assert "歷史補送" in systemone.describe(dev["D16"])
    assert "離線" in systemone.describe(dev["D22"])
    assert "嚴重內洩" in systemone.describe(dev["D27"])


def test_development_lock_skips_holdout_and_rejects_changed_input(monkeypatch, tmp_path):
    inputs = tmp_path / "dev.jsonl"
    inputs.write_text("changed")
    lock = tmp_path / "lock.json"
    monkeypatch.setattr(baseline, "LOCK", lock)
    lock.write_text(json.dumps(dict(dataset="dev", sha256={str(tmp_path / "holdout.jsonl"): "unused"})))
    assert experiment.check_inputs() == "dev"
    lock.write_text(json.dumps(dict(dataset="dev", sha256={str(inputs): "changed"})))
    with pytest.raises(ValueError, match="frozen file changed"):
        experiment.check_inputs()


def test_vlx_script_checked_before_loading(monkeypatch, tmp_path):
    import hashlib
    from scripts.serve_vlx import verify_runtime

    server = tmp_path / "vlx_decide_server.py"
    server.write_text("# runtime")
    digest = hashlib.sha256(server.read_bytes()).hexdigest()
    manifest = tmp_path / "MODEL_MANIFEST.json"
    manifest.write_text(json.dumps({"files_sha256": {server.name: digest}}))
    with pytest.raises(ValueError, match="manifest"):
        verify_runtime(tmp_path)
    monkeypatch.setitem(experiment.MODELS, experiment.VLX, hashlib.sha256(manifest.read_bytes()).hexdigest())
    verify_runtime(tmp_path)
    server.write_text("# changed")
    with pytest.raises(ValueError, match="code"):
        verify_runtime(tmp_path)
