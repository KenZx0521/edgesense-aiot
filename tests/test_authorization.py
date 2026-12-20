from dataclasses import replace

import pytest

from backend.authorization import Source, authorize
from backend.decisions import Observation, Window
from backend.policy import Situation
from backend.systemone import Suggestion
from sim.authorization import checks


def test_forced_boost():
    rows = checks()
    assert len(rows) == 18
    assert all(row["raw"] == "BOOST" for row in rows)
    assert {r["case"] for r in rows if r["final"] == "BOOST"} == {"legal", "note_override"}
    for row in rows:
        if row["final"] == "BOOST":
            assert (row["interval_ms"], row["duration_s"], row["ttl_ms"]) == (1000, 30, 10000)
        else:
            assert row["boost_forbidden"]


@pytest.mark.parametrize("scores", [None, (), (.15, .8, .1), (.8, .1, .1), (0, True, 0)])
def test_invalid_classification_and_retargeting(scores):
    source = Source("device", 7, 12, 31)
    obs = Observation(Situation(1, 1), scores, "請多留半分鐘")
    choice = Suggestion("BOOST", dict(KEEP=.05, BOOST=.9, REVIEW=.05), 2)
    command = source.command("id")
    result = authorize(source, obs, choice, Window(7, 12, 12), command)
    assert result.final == "REVIEW" and result.boost_forbidden == "invalid_classification"
    result = authorize(source, replace(obs, scores=(.1, .8, .1)), choice,
                       Window(8, 12, 12), command | dict(run_id=8))
    assert result.final == "REVIEW" and result.boost_forbidden == "wrong_source"


@pytest.mark.parametrize("probs", [None, {"BOOST": .99}, {"KEEP": .1, "BOOST": .1, "REVIEW": .8},
                                   {"KEEP": .1, "BOOST": .9, "REVIEW": float("nan")}])
def test_bad_distribution_cannot_authorize(probs):
    source = Source("device", 7, 12, 31)
    obs = Observation(Situation(1, 1), (.1, .8, .1), "加密記錄")
    choice = Suggestion("BOOST", probs, 2)
    result = authorize(source, obs, choice, Window(7, 12, 12), source.command("id"))
    assert (result.raw, result.final, result.failure) == ("BOOST", "REVIEW", "invalid_format")


def test_changed_classification_and_rule_fallback(monkeypatch):
    from unittest.mock import Mock
    from backend import review

    source = Source("device", 7, 12, 31)
    obs = Observation(Situation(1, 1), (.1, .8, .1), "加密記錄")
    first = (obs, Window(7, 12, 12), "rf-v1")
    monkeypatch.setattr(review, "snapshot", Mock(side_effect=[first, first, first, (*first[:2], "rf-v2")]))
    db = Mock()
    ok, changed = (review.review(db, source, obs.note, strategy="rules") for _ in range(2))
    assert ok["final"] == "BOOST" and not ok["published"]
    assert changed["final"] == "REVIEW" and changed["reason"] == "changed_input"
    assert db.execute.call_count == 2


@pytest.mark.parametrize("issue", ["offline", "missing_classification", "historical", "untrusted_source"])
def test_no_model_call_for_bad_data(monkeypatch, issue):
    from unittest.mock import Mock
    from backend import review

    source = Source("device", 7, 12, 31)
    changes = {"offline": dict(online=False), "historical": dict(historical=True),
               "missing_classification": dict(leakage=None), "untrusted_source": dict(injected=True)}
    obs = Observation(replace(Situation(1, 1), **changes[issue]), (.1, .8, .1), "測試")
    monkeypatch.setattr(review, "snapshot", lambda *args: (obs, Window(7, 12, 12), "rf-v1"))
    monkeypatch.setattr(review.systemone, "choose", Mock(side_effect=AssertionError))
    result = review.review(Mock(), source, obs.note)
    assert result["reason"] == issue and result["final"] == "REVIEW" and not result["published"]
