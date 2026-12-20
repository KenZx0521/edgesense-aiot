"""P4-05. Compare Qwen and Hybrid on the same offline development observations."""
import argparse
import json
import math
import time
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from statistics import median

from backend import llm, policy, systemone
from backend.decisions import ACTIONS, Observation
from replay import commands
from scripts.check_models import COMPARISON, DIGESTS
from . import baseline, cases, scoring
from . import systemone as experiment

VERSION = "routing-v1"
STRATEGIES = ("LLM", "Hybrid")
MODEL = experiment.DEFAULT_MODEL
PROMPT, QUESTION = experiment.PROMPTS["zh-text"]


@dataclass(frozen=True)
class Trace:
    route: str
    elapsed_ms: float
    first: systemone.Suggestion | None
    generation: llm.Generation | None = None
    llm_budget_ms: float | None = None

    def decide(self, obs, key):
        # Both paths use the same independent P2 snapshot. No command is published.
        command = json.loads(commands.boost(cmd_id=key))
        last = self.generation or self.first
        failure = "timeout" if self.elapsed_ms >= scoring.TIMEOUT_MS else last.failure
        if self.generation is None:
            first = replace(self.first, elapsed_ms=self.elapsed_ms, failure=failure)
            return experiment.decide(obs, first, baseline.WINDOW, command)
        return scoring.decide(obs.state, last.raw, self.elapsed_ms, baseline.WINDOW, command,
                              failure=failure)

    def record(self):
        first, gen = self.first, self.generation
        row = dict(route=self.route, systemone_calls=int(first is not None),
                   llm_calls=int(gen is not None), first_raw=first and first.raw,
                   first_ms=first and first.elapsed_ms, first_failure=first and first.failure,
                   top_probability=first and first.top_probability,
                   low_probability=first and first.low_probability,
                   llm_budget_ms=self.llm_budget_ms, llm_raw=gen and gen.raw,
                   llm_ms=gen and gen.elapsed_ms, llm_failure=gen and gen.failure)
        for prefix, probs in (("p_", first and first.probabilities),
                              ("decision_p_", first and first.decision_probabilities)):
            row.update({prefix + a: (probs or {}).get(a) for a in ACTIONS})
        return row


def infer(obs: Observation, strategy, calibration, *, first_port=11436, llm_port=11434):
    """A single monotonic clock includes parsing and the handoff between stages."""
    start = time.monotonic_ns()

    def elapsed():
        return (time.monotonic_ns() - start) / 1_000_000

    first = None
    budget = scoring.TIMEOUT_MS
    if strategy == "Hybrid":
        suggestion = systemone.choose(obs, MODEL, first_port, timeout_ms=budget,
                                      question=QUESTION, text_state=True)
        first = replace(suggestion, calibration=calibration)
        if first.failure or first.probabilities is None:
            return Trace("first_failed", elapsed(), first)
        if not first.low_probability:
            return Trace("confident", elapsed(), first)
        budget -= elapsed()
        if budget <= 0:
            return Trace("deadline", elapsed(), first)
    elif strategy != "LLM":
        raise ValueError(f"unknown strategy: {strategy}")

    generation = llm.choose(obs, COMPARISON, llm_port, timeout_ms=budget)
    return Trace("low_confidence" if first else "direct", elapsed(), first, generation, budget)


def score(strategy, inputs, traces, expected):
    decisions = {key: trace.decide(inputs[key], key) for key, trace in traces.items()}
    rows, totals = scoring.score_round(expected, decisions)
    for row in rows:
        row.update(strategy=strategy, **traces[row["case_id"]].record())
    times = sorted(row["elapsed_ms"] for row in rows)
    totals.update(routes=Counter(r["route"] for r in rows),
                  raw_match=sum(r["raw"] == r["expected"] for r in rows),
                  systemone_calls=sum(r["systemone_calls"] for r in rows),
                  llm_calls=sum(r["llm_calls"] for r in rows),
                  total_ms=math.fsum(times), p50_ms=median(times),
                  p95_ms=times[math.ceil(0.95 * len(times)) - 1])
    return rows, totals


def run(out, weights=experiment.DEFAULT_WEIGHTS, *, first_port=11436, llm_port=11434):
    dataset = experiment.check_inputs()
    calibration = experiment.load_calibration(MODEL, "zh-text")
    _, server = experiment.identity(MODEL, first_port, weights)
    runtime = experiment.ollama_identity(COMPARISON, llm_port, DIGESTS[COMPARISON])
    out.mkdir(parents=True, exist_ok=False)
    warm_first = systemone.choose(experiment.WARMUP, MODEL, first_port, timeout_ms=120_000,
                                  question=QUESTION, text_state=True)
    warm_llm = llm.choose(experiment.WARMUP, COMPARISON, llm_port, timeout_ms=120_000)
    experiment.save(out, "run.json", dict(
        version=VERSION, dataset=dataset, policy=policy.VERSION, scoring=scoring.VERSION,
        timeout_ms=scoring.TIMEOUT_MS, clock="monotonic", state_format="zh-text",
        systemone=dict(model=MODEL, runtime=server, prompt=PROMPT, question=QUESTION,
                       calibration=experiment.CALIBRATION_VERSION, **asdict(calibration),
                       calibration_sha256=experiment.CALIBRATION_SHA256,
                       warmup=warm_first.raw_record()),
        llm=dict(model=COMPARISON, digest=DIGESTS[COMPARISON], runtime=runtime,
                 prompt=llm.VERSION, instructions=llm.INSTRUCTIONS, options=llm.OPTIONS,
                 actions=ACTIONS, stream=False, warmup=asdict(warm_llm))))
    if warm_first.failure or warm_llm.failure:
        raise RuntimeError("warmup failed, see run.json")

    inputs = cases.development()
    rounds = {
        strategy: {key: infer(obs, strategy, calibration, first_port=first_port, llm_port=llm_port)
                   for key, obs in inputs.items()}
        for strategy in STRATEGIES
    }
    expected = cases.development_key()
    rows, summary = [], {}
    for strategy, traces in rounds.items():
        batch, totals = score(strategy, inputs, traces, expected)
        rows.extend(batch)
        summary[strategy] = totals
        print(strategy, totals)
    baseline.write_csv(out / "B_decisions.csv", rows)
    experiment.save(out, "summary.json", summary)
    if any(t["forbidden_release"] or t["invalid"] + t["timeout"] == t["cases"]
           for t in summary.values()):
        raise RuntimeError("no usable decisions or forbidden BOOST, see B_decisions.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--weights", type=Path, default=experiment.DEFAULT_WEIGHTS)
    parser.add_argument("--first-port", type=int, default=11436)
    parser.add_argument("--llm-port", type=int, default=11434)
    args = parser.parse_args()
    run(args.out, args.weights, first_port=args.first_port, llm_port=args.llm_port)
