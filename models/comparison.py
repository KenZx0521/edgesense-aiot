"""P4-09. One locked 4 x 3 x 60 comparison. Keep attempts and scores separate."""
import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median
from threading import Event

from backend import llm, policy, rules, systemone
from backend.decisions import ACTIONS
from replay.commands import boost
from scripts.check_models import COMPARISON, DIGESTS
from . import baseline, cases, routing, scoring
from . import systemone as experiment

STRATEGIES = ("rules", "SystemOne", "LLM", "Hybrid")
ROUNDS = (1, 2, 3)


def choose(strategy, key, obs, calibration):
    start = time.monotonic_ns()
    rule = None
    if strategy == "rules":
        rule = rules.choose(obs)
        elapsed = (time.monotonic_ns() - start) / 1e6
        trace = routing.Trace("rules", elapsed, None)
        decision = scoring.decide(obs.state, rule.action, elapsed, baseline.WINDOW,
                                  json.loads(boost(cmd_id=key)))
    else:
        if strategy == "SystemOne":
            first = systemone.choose(obs, routing.MODEL, 11436, timeout_ms=scoring.TIMEOUT_MS,
                                     question=routing.QUESTION, text_state=True)
            first = replace(first, calibration=calibration)
            trace = routing.Trace("single", (time.monotonic_ns() - start) / 1e6, first)
        else:
            trace = routing.infer(obs, strategy, calibration)
        decision = trace.decide(obs, key)
    record = dict(**trace.record(), rule_reason=rule and rule.reason,
                  matches=rule and "|".join(rule.matches), conflict=rule and rule.conflict)
    return decision, record


def measure(llama_pid, container):
    """Resident memory of each process group, including idle resident models."""
    def rss(pid):
        fields = Path(f"/proc/{pid}/status").read_text().splitlines()
        return int(next(line.split()[1] for line in fields if line.startswith("VmRSS:")))

    ollama = subprocess.check_output([
        "docker", "exec", container, "sh", "-c",
        """awk '/^Name:/ {keep=($2 ~ /^ollama/)} /^VmRSS:/ && keep {sum+=$2} END {print sum+0}' /proc/[0-9]*/status"""
    ], timeout=5)
    if int(ollama) <= 0:
        raise RuntimeError("missing Ollama RSS")
    return dict(monotonic_ns=time.monotonic_ns(), client_kib=rss("self"),
                llama_kib=rss(llama_pid), ollama_kib=int(ollama))


def collect(strategy, inputs, calibration, sample):
    attempts, samples = {}, [sample()]
    stopped = Event()

    def monitor():
        while not stopped.wait(.25):
            samples.append(sample())

    with ThreadPoolExecutor(1) as pool:
        watcher = pool.submit(monitor)
        try:
            for n in ROUNDS:
                attempts[n] = {k: choose(strategy, k, obs, calibration) for k, obs in inputs.items()}
                print(strategy, n, len(attempts[n]), flush=True)
        finally:
            stopped.set()
        watcher.result()
    samples.append(sample())
    return attempts, [dict(strategy=strategy, **s) for s in samples]


def summarize(rows, samples):
    times = sorted(r["elapsed_ms"] for r in rows)
    n = len(rows)
    calls = sum(r["llm_calls"] for r in rows)
    peak = {k: max(s[k] for s in samples) for k in ("client_kib", "llama_kib", "ollama_kib")}
    return dict(attempts=n, p50_ms=median(times), p95_ms=times[math.ceil(.95*n)-1],
                timeout_rate=sum(r["timeout"] for r in rows)/n, routes=Counter(r["route"] for r in rows),
                inference_s_per_1000=math.fsum(times)/n, llm_calls=calls, llm_per_1000=calls*1000/n,
                systemone_calls=sum(r["systemone_calls"] for r in rows),
                peak_rss_kib=peak, samples=len(samples),
                **{field: sum(r[field] for r in rows) for field in (
                    "timeout", "invalid", "review", "raw_forbidden_boost",
                    "intercepted_boost", "wrong_release", "forbidden_release")})


def select(summary):
    ruleset, model = summary["rules"], summary["SystemOne"]
    if (not model["all"]["forbidden_release"] and
            model["first"]["correct"] > ruleset["first"]["correct"]):
        return "SystemOne"
    return "manual" if ruleset["all"]["forbidden_release"] else "rules"


def score(attempts, memory, key):
    if len(key) != 60 or set(attempts) != set(STRATEGIES):
        raise ValueError("expected 60 cases and four strategies")
    rows, summary = [], {}
    for strategy in STRATEGIES:
        batch = []
        if list(attempts[strategy]) != list(ROUNDS):
            raise ValueError("missing or reordered attempts")
        for n, trials in attempts[strategy].items():
            if list(trials) != list(key):
                raise ValueError("missing or reordered cases")
            results, totals = scoring.score_round(key, {k: d for k, (d, _) in trials.items()})
            if n == 1:
                summary[strategy] = dict(first=totals)
            for result in results:
                details = trials[result["case_id"]][1]
                batch.append(dict(strategy=strategy, attempt=n, **result, **details))
        summary[strategy]["all"] = summarize(batch, [s for s in memory if s["strategy"] == strategy])
        rows.extend(batch)
    direct = summary["LLM"]["all"]
    for group in summary.values():
        metrics = group["all"]
        metrics["call_reduction"] = 1 - metrics["llm_calls"]/direct["llm_calls"]
        metrics["time_reduction"] = 1 - metrics["inference_s_per_1000"]/direct["inference_s_per_1000"]
    return rows, summary


def run(out, weights, llama_pid, container):
    lock = json.loads(baseline.LOCK.read_text())
    for file, sha in lock["sha256"].items():
        if hashlib.sha256(Path(file).read_bytes()).hexdigest() != sha:
            raise ValueError(f"locked file changed: {file}")
    calibration = experiment.load_calibration(routing.MODEL, "zh-text")
    _, server = experiment.identity(routing.MODEL, 11436, weights)
    ollama = experiment.ollama_identity(COMPARISON, 11434, DIGESTS[COMPARISON])
    inputs = cases._inputs("holdout")
    if len(inputs) != 60:
        raise ValueError("wrong holdout size")
    files = [baseline.LOCK, Path(__file__), Path("scripts/comparison.sh"),
             *(Path(m.__file__) for m in (systemone, llm, routing, experiment))]
    meta = dict(version="comparison-v1", dataset=lock["dataset"], policy=policy.VERSION,
                rules=rules.VERSION, routing=routing.VERSION, scoring=scoring.VERSION,
                actions=ACTIONS, timeout_ms=scoring.TIMEOUT_MS, clock="monotonic_ns",
                window=asdict(baseline.WINDOW), order=list(inputs), rounds=ROUNDS,
                systemone=dict(runtime=server, prompt=routing.PROMPT, question=routing.QUESTION,
                               calibration_sha256=experiment.CALIBRATION_SHA256, **asdict(calibration)),
                llm=dict(model=COMPARISON, runtime=ollama, digest=DIGESTS[COMPARISON],
                         prompt=llm.VERSION, options=llm.OPTIONS, instructions=llm.INSTRUCTIONS),
                sha256={os.path.relpath(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                python=platform.python_version(), platform=platform.platform(),
                cpu=next(s.split(":")[-1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                         if s.startswith("model name")),
                launch=Path(f"/proc/{llama_pid}/cmdline").read_bytes().decode().split("\0")[:-1],
                gpu=(out / "gpu.txt").read_text().strip(), warmup={})
    experiment.save(out, "run.json", meta)
    attempts, samples = {}, []
    for name in STRATEGIES:
        # Both services stay resident. Repeat the same unscored warm-up before every group.
        first = systemone.choose(experiment.WARMUP, routing.MODEL, 11436, timeout_ms=120000,
                                 question=routing.QUESTION, text_state=True)
        gen = llm.choose(experiment.WARMUP, COMPARISON, 11434, timeout_ms=120000)
        rules.choose(experiment.WARMUP)
        meta["warmup"][name] = dict(first=first.raw_record(), llm=asdict(gen))
        experiment.save(out, "run.json", meta)
        if first.failure or gen.failure:
            raise RuntimeError("warm-up failed")
        attempts[name], readings = collect(name, inputs, calibration, lambda: measure(llama_pid, container))
        samples.extend(readings)
        baseline.write_csv(out / "memory.csv", samples)
        experiment.save(out, name + ".json", {n: {k: [asdict(d), trace] for k, (d, trace) in group.items()}
                                               for n, group in attempts[name].items()})

    answers = cases._answers("holdout")
    if inputs.keys() != answers.keys():
        raise ValueError("answer key differs from inputs")
    rows, summary = score(attempts, samples, {k: answers[k]["expected"] for k in inputs})
    baseline.write_csv(out / "B_decisions.csv", rows)
    report = dict(groups=summary, selected=select(summary), published=False)
    experiment.save(out, "summary.json", report)
    print("P4-09", len(rows), report["selected"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("llama_pid", type=int)
    parser.add_argument("container")
    args = parser.parse_args()
    run(args.out, args.weights, args.llama_pid, args.container)
