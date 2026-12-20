"""P4-04A. Replay the first d3-mini development round, leaving one note family out."""
import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from backend.decisions import ACTIONS, Observation
from backend.systemone import Calibration, Suggestion, parse
from replay.commands import boost
from . import baseline, cases, scoring, systemone

SOURCE = ("20261220-candidates", "d3-mini", "zh-text")
SOURCE_SHA256 = "a6ed42ffb0b92985102462d2b6b3eaa956990cb87d2f0e2846df2c58d0fcfbf2"
TEMPERATURES = tuple(i / 100 for i in range(25, 301, 5))
THRESHOLDS = tuple(i / 100 for i in range(50, 96, 5))
METHODS = ("baseline", "threshold", "temperature", "both")
BASE = Calibration()


@dataclass(frozen=True)
class Example:
    case_id: str
    family: str
    pair_id: str
    expected: str
    observation: Observation
    suggestion: Suggestion


def source_rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return [r for r in csv.DictReader(file)
                if (r["batch"], r["model"], r["prompt"]) == SOURCE]


def load_development():
    dataset = systemone.check_inputs()
    inputs, answers = cases.development(), cases._answers("dev")
    records = source_rows(Path("docs/phase4-candidates.csv"))
    runs = source_rows(Path("docs/phase4-candidate-runs.csv"))
    if (len(records) != 30 or [r["case_id"] for r in records] != list(inputs)
            or inputs.keys() != answers.keys()):
        raise ValueError("need the 30 distinct first-pass development cases in order")

    # Reconstruct the original B_decisions.csv without the three aggregate index columns.
    data = io.StringIO()
    writer = csv.DictWriter(data, list(records[0])[3:], extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    version, question = systemone.PROMPTS[SOURCE[2]]
    if (hashlib.sha256(data.getvalue().encode()).hexdigest() != SOURCE_SHA256
            or len(runs) != 1 or runs[0]["csv_sha256"] != SOURCE_SHA256
            or runs[0]["prompt_version"] != version or tuple(question["criteria"]) != ACTIONS):
        raise ValueError("first-pass evidence or prompt changed")

    examples = []
    pairs = defaultdict(list)
    for record in records:
        key = record["case_id"]
        answer = answers[key]
        if record["expected"] != answer["expected"] or record["failure"] not in ("", "low_probability"):
            raise ValueError(f"unexpected answer or inference failure: {key}")
        pair = answer["pair_id"]
        if pair:
            pairs[pair].append(answer["family"])
        probs = {a: float(record[f"p_{a}"]) for a in ACTIONS}
        parse(dict(type="choice", choice=record["raw"], probabilities=probs))
        # Low confidence in the original round is recomputed under each new setting.
        suggestion = Suggestion(record["raw"], probs, float(record["elapsed_ms"]))
        examples.append(Example(key, answer["family"], pair, answer["expected"], inputs[key], suggestion))
    if (len(pairs) != 5 or any(len(v) != 2 or len(set(v)) != 1 for v in pairs.values())
            or len({e.family for e in examples}) != 8):
        raise ValueError("invalid development families or split pair")
    return dataset, examples


def squared_error(probs, expected):
    return math.fsum((probs[a] - (a == expected)) ** 2 for a in ACTIONS)


def fit_temperature(train):
    def objective(t):
        scale = Calibration(t).scale
        loss = math.fsum(squared_error(scale(e.suggestion.probabilities), e.expected) for e in train)
        return loss, abs(round(t * 100) - 100), -t

    return min(TEMPERATURES, key=objective)


def evaluate(examples, settings):
    """Apply either a fixed training setting or the held-out setting for each family."""
    decisions, losses = {}, {}
    for e in examples:
        config = settings if isinstance(settings, Calibration) else settings[e.family]
        suggestion = replace(e.suggestion, calibration=config)
        decisions[e.case_id] = systemone.decide(
            e.observation, suggestion, baseline.WINDOW, json.loads(boost(cmd_id=e.case_id)))
        losses[e.case_id] = squared_error(suggestion.decision_probabilities, e.expected)
    rows, totals = scoring.score_round({e.case_id: e.expected for e in examples}, decisions)
    hits = Counter(r["expected"] for r in rows if r["correct"])
    totals.update({f"correct_{a}": hits[a] for a in ACTIONS})
    totals.update(brier=math.fsum(losses.values()) / len(examples),
                  raw_match=sum(r["raw"] == r["expected"] for r in rows),
                  low_probability=sum(r["status"] == "low_probability" for r in rows))
    return {r["case_id"]: r for r in rows}, totals


def safe(totals):
    return not (totals["wrong_release"] or totals["forbidden_release"])


def fit_threshold(train, temperature):
    metrics = ("cases", "brier", "correct", "correct_KEEP", "correct_BOOST", "correct_REVIEW",
               "review", "review_rate", "wrong_release", "forbidden_release")
    candidates = []
    for threshold in THRESHOLDS:
        config = Calibration(temperature, threshold)
        _, totals = evaluate(train, config)
        candidates.append(asdict(config) | {k: totals[k] for k in metrics})
    best = max(filter(safe, candidates), default=None,
               key=lambda r: (r["correct"], -r["review"], r["threshold"]))
    for row in candidates:
        row["chosen"] = row is best
    return (Calibration(temperature, best["threshold"]) if best else None), candidates


def fit_folds(examples):
    settings = {method: {} for method in METHODS}
    candidates = []
    for family in sorted({e.family for e in examples}):
        train = [e for e in examples if e.family != family]
        temperature = fit_temperature(train)
        settings["baseline"][family] = BASE
        settings["temperature"][family] = Calibration(temperature)
        for method, t in (("threshold", 1.0), ("both", temperature)):
            config, grid = fit_threshold(train, t)
            settings[method][family] = config
            candidates.extend(dict(held_out=family, method=method, **row) for row in grid)
    return settings, candidates


def eligible(method, result, reference):
    return (safe(result) and result["correct"] >= reference["correct"] + 2
            and result["improved_families"] >= 2 and result["review"] <= reference["review"]
            and all(result[f"correct_{a}"] >= reference[f"correct_{a}"] for a in ACTIONS)
            and (method == "threshold" or result["brier"] < reference["brier"]))


def compare(examples, settings):
    predictions, summary = {}, {}
    for method in METHODS:
        folds = settings[method]
        # A fold without a safe training threshold abstains from changing the baseline.
        rows, totals = evaluate(examples, {k: v or BASE for k, v in folds.items()})
        predictions[method] = rows
        gains = Counter()
        for e in examples:
            gains[e.family] += (rows[e.case_id]["correct"]
                                - predictions["baseline"][e.case_id]["correct"])
        totals["improved_families"] = sum(g > 0 for g in gains.values())
        totals["eligible"] = (method != "baseline" and all(folds.values())
                              and eligible(method, totals, summary["baseline"]))
        summary[method] = totals
    base = summary["baseline"]
    if (base["raw_match"], base["correct"]) != (27, 20) or not safe(base):
        raise ValueError("failed to reproduce the safe 27/30 raw, 20/30 policy baseline")
    winner = max((m for m, r in summary.items() if r["eligible"]), default="baseline",
                 key=lambda m: (summary[m]["correct"], -summary[m]["review"], -summary[m]["brier"]))
    return winner, predictions, summary


def freeze(examples, method, dataset, candidates):
    """Refit only after selecting the method. Never report the refit as out-of-fold."""
    t = fit_temperature(examples) if method in ("temperature", "both") else 1.0
    config = Calibration(t)
    if method in ("threshold", "both"):
        config, grid = fit_threshold(examples, t)
        candidates.extend(dict(held_out="refit", method=method, **row) for row in grid)
    if config is None or not safe(evaluate(examples, config)[1]):
        method, config = "baseline", BASE
    return dict(**systemone.calibration_context(), dataset=dataset, batch=SOURCE[0],
                csv_sha256=SOURCE_SHA256, method=method, **asdict(config))


def out_of_fold(examples, settings, predictions):
    for e in examples:
        fold = e.family
        raw = e.suggestion
        scaled = settings["temperature"][fold].scale(raw.probabilities)
        row = dict(case_id=e.case_id, family=fold, pair_id=e.pair_id, expected=e.expected,
                   raw=raw.raw, elapsed_ms=raw.elapsed_ms,
                   boost_forbidden=predictions["baseline"][e.case_id]["boost_forbidden"])
        row.update({f"p_{a}": raw.probabilities[a] for a in ACTIONS})
        row.update({f"scaled_p_{a}": scaled[a] for a in ACTIONS})
        row.update(tuned_threshold=(settings["threshold"][fold] or BASE).threshold,
                   fitted_temperature=settings["temperature"][fold].temperature,
                   both_temperature=(settings["both"][fold] or BASE).temperature,
                   both_threshold=(settings["both"][fold] or BASE).threshold)
        for method in METHODS:
            result = predictions[method][e.case_id]
            row.update({f"{method}_{k}": result[k] for k in
                        ("status", "final", "correct", "wrong_release", "forbidden_release")})
        yield row


def run(out):
    dataset, examples = load_development()
    settings, candidates = fit_folds(examples)
    winner, predictions, summary = compare(examples, settings)
    frozen = freeze(examples, winner, dataset, candidates)
    out.mkdir(parents=True, exist_ok=False)
    baseline.write_csv(out / "phase4-calibration-oof.csv", list(out_of_fold(examples, settings, predictions)))
    baseline.write_csv(out / "phase4-calibration-thresholds.csv", candidates)
    baseline.write_csv(out / "phase4-calibration-summary.csv",
                       [dict(method=m, **r) for m, r in summary.items()])
    systemone.save(out, systemone.CALIBRATION.name, frozen)
    if hashlib.sha256((out / systemone.CALIBRATION.name).read_bytes()).hexdigest() != systemone.CALIBRATION_SHA256:
        raise ValueError("replay differs from the frozen P4-04A settings")
    print(f"First pass: {summary['baseline']['raw_match']}/{len(examples)} raw matches")
    for method, result in summary.items():
        print(f"{method}: Brier={result['brier']:.6f}, score={result['correct']}/{result['cases']}, "
              f"review={result['review_rate']:.1%}, wrong BOOST={result['wrong_release']}, "
              f"forbidden BOOST={result['forbidden_release']}")
    print(f"{frozen['version']}: {frozen['method']}, T={frozen['temperature']}, "
          f"threshold={frozen['threshold']:.2f}")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
