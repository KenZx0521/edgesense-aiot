import csv
import json
import math
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest

from backend import systemone
from backend.decisions import ACTIONS, Observation
from backend.policy import Situation
from backend.systemone import Calibration, Suggestion
from models import baseline, calibration, cases
from models import systemone as experiment
from replay.commands import boost

OBS = Observation(Situation(1, 1), (0.1, 0.85, 0.05), "多留幾筆")
COMMAND = json.loads(boost())


def proposal(p, elapsed=10, config=Calibration()):
    probs = dict(KEEP=(1 - p) / 2, BOOST=p, REVIEW=(1 - p) / 2)
    return Suggestion("BOOST", probs, elapsed, calibration=config)


def test_temperature_is_applied_only_to_the_action_distribution():
    s = proposal(0.5, config=Calibration(0.5, 2/3))
    assert s.decision_probabilities == pytest.approx(dict(KEEP=1/6, BOOST=2/3, REVIEW=1/6))
    assert s.probabilities == dict(KEEP=0.25, BOOST=0.5, REVIEW=0.25)
    assert not s.low_probability
    assert experiment.decide(OBS, s, baseline.WINDOW, COMMAND).final == "BOOST"
    assert OBS.scores == (0.1, 0.85, 0.05)
    assert calibration.squared_error(s.probabilities, "BOOST") == 0.375
    assert Calibration(2).scale(dict(KEEP=0, BOOST=1, REVIEW=0)) == dict(KEEP=0, BOOST=1, REVIEW=0)
    for t, threshold in [(0, 0.8), (math.nan, 0.5), (True, 0.5), (1, math.inf), (1, 0)]:
        with pytest.raises(ValueError):
            Calibration(t, threshold)


@pytest.mark.parametrize("threshold", [0.80, 0.50])
def test_threshold_deadline_and_authorization(threshold):
    config = Calibration() if threshold == 0.80 else experiment.load_calibration("d3-mini", "zh-text")
    assert config == Calibration(1, threshold)
    valid = proposal(threshold, 1999.99, config)

    def decision(s, state=OBS.state, command=COMMAND):
        return experiment.decide(replace(OBS, state=state), s, baseline.WINDOW, command)

    assert decision(valid).final == "BOOST"
    assert decision(proposal(math.nextafter(threshold, 0), 10, config)).status == "low_probability"
    timeout = decision(replace(valid, elapsed_ms=2000))
    assert (timeout.status, timeout.final) == ("timeout", "REVIEW")
    for changes in (dict(leakage=2), dict(online=False), dict(complete=False),
                    dict(historical=True), dict(injected=True), dict(registered=False)):
        blocked = decision(valid, replace(OBS.state, **changes))
        assert (blocked.status, blocked.final) == ("blocked", "REVIEW")
    assert decision(valid, command=COMMAND | {"duration_s": 60}).status == "blocked"
    assert decision(replace(valid, probabilities=None)).status == "invalid"
    assert decision(replace(valid, failure="unavailable")).final == "REVIEW"


def test_first_pass_only_and_reproducible_without_holdout(monkeypatch, tmp_path):
    original = Path.open

    def check_path(self, *args, **kwargs):
        assert not self.name.startswith("holdout")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", check_path)
    monkeypatch.setattr(systemone, "request", lambda *a, **kw: pytest.fail("unexpected inference"))
    out = tmp_path / "evidence"
    calibration.run(out)
    assert (out / experiment.CALIBRATION.name).read_bytes() == experiment.CALIBRATION.read_bytes()
    for name in ("oof", "thresholds", "summary"):
        file = f"phase4-calibration-{name}.csv"
        assert (out / file).read_bytes() == (Path("docs") / file).read_bytes()
    with (out / "phase4-calibration-oof.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [r["case_id"] for r in rows] == list(cases.development())
    pairs = defaultdict(list)
    for row in rows:
        if row["pair_id"]:
            pairs[row["pair_id"]].append(row["family"])
        assert math.fsum(float(row["scaled_p_" + a]) for a in ACTIONS) == pytest.approx(1)
        assert max(ACTIONS, key=lambda a: float(row["scaled_p_" + a])) == row["raw"]
    assert len(pairs) == 5 and all(len(p) == 2 and p[0] == p[1] for p in pairs.values())
    assert {r["case_id"] for r in rows if r["threshold_correct"] == "False"} == {"D13", "D22", "D30"}


def test_each_fit_excludes_the_entire_held_out_family(monkeypatch):
    _, examples = calibration.load_development()
    train_sets = []
    fit_t, fit_cut = calibration.fit_temperature, calibration.fit_threshold

    def temperature(train):
        train_sets.append({e.case_id for e in train})
        return fit_t(train)

    def threshold(train, t):
        assert {e.case_id for e in train} == train_sets[-1]
        return fit_cut(train, t)

    monkeypatch.setattr(calibration, "fit_temperature", temperature)
    monkeypatch.setattr(calibration, "fit_threshold", threshold)
    settings, candidates = calibration.fit_folds(examples)
    assert len(train_sets) == 8 and len(candidates) == 8 * 2 * 10
    for held_out, train in zip(settings["baseline"], train_sets, strict=True):
        assert train == {e.case_id for e in examples if e.family != held_out}
        for method in ("threshold", "both"):
            grid = [r for r in candidates if r["held_out"] == held_out and r["method"] == method]
            assert [r["threshold"] for r in grid] == list(calibration.THRESHOLDS)
            selected, = (r for r in grid if r["chosen"])
            assert selected["threshold"] == settings[method][held_out].threshold
    winner, _, totals = calibration.compare(examples, settings)
    assert winner == "threshold"
    assert [r["correct"] for r in totals.values()] == [20, 27, 20, 26]
    assert [r["review"] for r in totals.values()] == [13, 9, 13, 9]
    assert all(r["raw_match"] == 27 and r["cases"] == 30 and calibration.safe(r)
               for r in totals.values())
    assert totals["baseline"]["brier"] == pytest.approx(0.1938236134)
    assert totals["temperature"]["brier"] == pytest.approx(0.2144931751)
    assert totals["both"]["eligible"] is False
    for change in (dict(correct=21), dict(improved_families=1), dict(wrong_release=1),
                   dict(forbidden_release=1), dict(correct_KEEP=9), dict(review=14)):
        assert not calibration.eligible("threshold", totals["threshold"] | change, totals["baseline"])
    same = dict.fromkeys(calibration.METHODS, settings["baseline"])
    assert calibration.compare(examples, same)[0] == "baseline"


def test_unsafe_thresholds_and_refit_fallback():
    wrong = calibration.Example("bad", "a", "", "KEEP", OBS, proposal(0.75))
    good = replace(wrong, case_id="good", expected="BOOST", suggestion=proposal(0.9))
    config, grid = calibration.fit_threshold([wrong, good], 1)
    assert config == Calibration(1, 0.9)
    assert all(not r["chosen"] for r in grid if r["wrong_release"])
    unsafe = replace(wrong, suggestion=proposal(0.99))
    assert calibration.fit_threshold([unsafe], 1)[0] is None
    saved = calibration.freeze([unsafe], "threshold", "test", [])
    assert (saved["method"], saved["temperature"], saved["threshold"]) == ("baseline", 1, 0.8)


def test_evidence_and_settings_reject_tampering(monkeypatch, tmp_path):
    read = calibration.source_rows
    changed = read(Path("docs/phase4-candidates.csv"))
    changed[0]["p_KEEP"] = "1"
    monkeypatch.setattr(calibration, "source_rows",
                        lambda path: changed if path.name == "phase4-candidates.csv" else read(path))
    with pytest.raises(ValueError, match="evidence"):
        calibration.load_development()
    changed.pop()
    with pytest.raises(ValueError, match="30 distinct"):
        calibration.load_development()
    for model, prompt in (("d3-mini", "zh"), ("d1:3b", "zh-text")):
        with pytest.raises(ValueError, match="does not match"):
            experiment.load_calibration(model, prompt)
    config = tmp_path / "changed.json"
    config.write_text(json.dumps(json.loads(experiment.CALIBRATION.read_text()) | {"threshold": 0.4}))
    monkeypatch.setattr(experiment, "CALIBRATION", config)
    with pytest.raises(ValueError, match="file changed"):
        experiment.load_calibration("d3-mini", "zh-text")


def test_frozen_system_one_replay(monkeypatch, tmp_path):
    _, examples = calibration.load_development()
    replies = iter([proposal(0.75), *(e.suggestion for e in examples)])
    monkeypatch.setattr(experiment, "identity", lambda *a: ("d3-mini", {"test": True}))
    monkeypatch.setattr(systemone, "choose", lambda *a, **kw: next(replies))
    out = tmp_path / "frozen"
    experiment.run(out, frozen=True)
    metadata = json.loads((out / "run.json").read_text())
    assert metadata["calibration"] == "decision-calibration-v1"
    assert (metadata["temperature"], metadata["threshold"], metadata["timeout_ms"]) == (1, 0.5, 2000)
    totals = json.loads((out / "summary.json").read_text())
    assert totals["correct"] == 27 and totals["low_probability"] == 0 and calibration.safe(totals)
    with (out / "B_decisions.csv").open() as f:
        rows = {r["case_id"]: r for r in csv.DictReader(f)}
    assert rows["D18"]["decision_p_BOOST"] == rows["D18"]["p_BOOST"]
    assert rows["D18"]["final"] == "BOOST" and rows["D22"]["status"] == "blocked"
