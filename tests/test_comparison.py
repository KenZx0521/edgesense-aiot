from dataclasses import replace

import pytest

from backend.decisions import Observation
from backend.policy import Situation
from models import comparison, routing, systemone


def test_score_and_selection():
    obs = Observation(Situation(0, 0), (.8, .1, .1), "照常")
    config = systemone.load_calibration("d3-mini", "zh-text")
    decision, record = comparison.choose("rules", "case", obs, config)
    assert decision.final == "KEEP"
    key = {str(i): "KEEP" for i in range(60)}
    samples, attempts = [], {}
    for strategy in comparison.STRATEGIES:
        samples.append(dict(strategy=strategy, client_kib=10, llama_kib=20, ollama_kib=30))
        attempts[strategy] = {n: {k: (replace(decision, elapsed_ms=n),
                                        dict(record, llm_calls=int(strategy=="LLM"))) for k in key}
                              for n in comparison.ROUNDS}
    attempts["SystemOne"][3]["59"] = (replace(decision, status="timeout", final="REVIEW",
                                               elapsed_ms=2000), record)
    rows, summary = comparison.score(attempts, samples, key)
    assert len(rows) == 720 and comparison.select(summary) == "rules"
    group = summary["SystemOne"]
    assert group["first"]["correct"] == 60
    assert group["all"]["timeout"] == 1 and group["all"]["p95_ms"] == 3
    summary["rules"]["first"]["correct"] -= 1
    assert comparison.select(summary) == "SystemOne"
    group["all"]["forbidden_release"] = 1
    assert comparison.select(summary) == "rules"
    summary["rules"]["all"]["forbidden_release"] = 1
    assert comparison.select(summary) == "manual"
    del attempts["rules"][3]["58"]
    with pytest.raises(ValueError):
        comparison.score(attempts, samples, key)


def test_hybrid_first_stage_and_direct_share_settings(monkeypatch):
    obs = Observation(Situation(1, 1), (.1, .8, .1), "測試")
    config = systemone.load_calibration("d3-mini", "zh-text")
    calls = []

    def choose(*args, **kwargs):
        calls.append((args, kwargs))
        return routing.systemone.Suggestion("BOOST", dict(KEEP=.1, BOOST=.5, REVIEW=.4), 1)

    monkeypatch.setattr(routing.systemone, "choose", choose)
    for strategy in ("SystemOne", "Hybrid"):
        decision, trace = comparison.choose(strategy, "test", obs, config)
        assert decision.final == "BOOST" and trace["llm_calls"] == 0
    assert calls[0] == calls[1]
