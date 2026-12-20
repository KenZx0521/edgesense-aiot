import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import pytest

from backend import systemone
from backend.decisions import ACTIONS
from models import compare_decisions as compare
from models.systemone import VLX, run_development
from scripts.serve_chinese_decision import answer, render


def test_verify_files_and_reject_wrong_server(monkeypatch, tmp_path):
    digest = hashlib.sha256(b"fixture").hexdigest()
    model = dict(file="test.gguf", sha256=digest, files_sha256={"tokenizer.json": digest})
    monkeypatch.setitem(compare.CANDIDATES, "test", model)
    for name in ("test.gguf", "tokenizer.json"):
        (tmp_path / name).write_bytes(b"fixture")
    assert compare.verify("test", tmp_path) == model
    monkeypatch.setattr(systemone, "request", lambda *a, **kw: {"data": [{"id": "other"}]})
    with pytest.raises(ValueError, match="alias"):
        compare.compare("test", tmp_path, tmp_path / "out", 11436)
    assert not (tmp_path / "out").exists()
    for name in ("test.gguf", "tokenizer.json"):
        (tmp_path / name).write_bytes(b"changed")
        with pytest.raises(ValueError, match="SHA-256"):
            compare.verify("test", tmp_path)
        (tmp_path / name).write_bytes(b"fixture")


def test_candidate_warmup_preserves_raw_schema(monkeypatch, tmp_path):
    monkeypatch.setattr(compare, "verify", lambda *a: compare.CANDIDATES["d3-mini"])
    monkeypatch.setattr(compare, "candidate_runtime", lambda *a: {"id": "d3-mini"})
    probs = dict(KEEP=0.8, BOOST=0.1, REVIEW=0.1)
    monkeypatch.setattr(systemone, "choose", lambda *a, **kw: systemone.Suggestion("KEEP", probs, 10))
    out = tmp_path / "candidates"
    compare.compare("d3-mini", tmp_path, out, 11436)
    for prompt in compare.PROMPTS:
        run = json.loads((out / prompt / "run.json").read_text())
        assert run["warmup"] == dict(raw="KEEP", probabilities=probs, elapsed_ms=10, failure=None)


def test_chinese_template_and_temperature():
    prompt = render({"note": "交班"}, systemone.QUESTION)
    assert '{"note":"交班"}' in prompt
    assert prompt.index("A: KEEP") < prompt.index("B: BOOST") < prompt.index("C: REVIEW")
    assert prompt.endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n")
    with pytest.raises(ValueError):
        render("交班", dict(systemone.QUESTION, criteria=dict.fromkeys(reversed(ACTIONS))))
    result = answer([1000, 1000 + 2 * math.log(8), 1000], 2)
    assert result["choice"] == "BOOST"
    assert systemone.parse(result) == pytest.approx(dict(KEEP=0.1, BOOST=0.8, REVIEW=0.1))


@pytest.mark.parametrize("logits,temp", [
    ([1, 2], 1), ([1, math.nan, 3], 1), ([1, 2, 3], 0), ([1, 2, 3], math.inf),
])
def test_bad_logits(logits, temp):
    with pytest.raises(ValueError):
        answer(logits, temp)


def records(name):
    with (Path("docs") / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_rescore_candidate_evidence(monkeypatch):
    vlx = {(r["prompt"], r["case_id"]): r["correct"] == "True"
           for r in records("phase4-systemone.csv") if r["model"] == VLX}
    batches = defaultdict(list)
    for row in records("phase4-candidates.csv"):
        batches[row["batch"], row["model"], row["prompt"]].append(row)
    assert len(batches) == 30
    for summary in records("phase4-candidate-runs.csv"):
        model, prompt = summary["model"], summary["prompt"]
        rows = batches.pop((summary["batch"], model, prompt))
        assert model in compare.CANDIDATES and len(rows) == 30
        assert summary["prompt_version"] == compare.PROMPTS[prompt][0]
        inputs = iter(rows)

        def replay(*args, **kwargs):
            r = next(inputs)
            probs = {a: float(r["p_" + a]) for a in ACTIONS}
            systemone.parse(dict(type="choice", choice=r["raw"], probabilities=probs))
            return systemone.Suggestion(r["raw"], probs, float(r["elapsed_ms"]))

        monkeypatch.setattr(systemone, "choose", replay)
        decisions, totals = run_development(model, 11436, compare.PROMPTS[prompt][1],
                                            text_state=prompt == "zh-text")
        for row, decision in zip(rows, decisions, strict=True):
            for key, value in decision.items():
                assert row[key] == ("" if value is None else str(value))
        for key, value in totals.items():
            assert float(summary[key]) == value
        assert int(summary["vs_vlx"]) == totals["correct"] - sum(
            vlx[prompt, r["case_id"]] for r in rows)
    assert not batches
