"""P4-04. Score a single warm, local, zero-shot pass over development data."""
import argparse
import hashlib
import json
import math
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median

from backend import policy, systemone
from backend.decisions import ACTIONS, Observation
from replay import commands
from scripts.check_models import DECISION, DIGESTS
from . import baseline, cases, scoring

DEFAULT_MODEL = "d3-mini"
DEFAULT_WEIGHTS = Path("artifacts/phase4") / DEFAULT_MODEL
CALIBRATION = Path(__file__).with_name("decision_calibration.json")
CALIBRATION_VERSION = "decision-calibration-v1"
CALIBRATION_SHA256 = "ca3e42f6b7b22e1bd8b8e9eea7aeb458d1788567a0eeccea1de6333d7504d5eb"
CANDIDATES = json.loads(Path(__file__).with_name("decision_candidates.json").read_text())
VLX = "VLX-Decide-1.0-2B"
# GGUF file digest, Ollama manifest digests, or the verified VLX package manifest.
MODELS = {
    DEFAULT_MODEL: CANDIDATES[DEFAULT_MODEL]["sha256"],
    DECISION: DIGESTS[DECISION],
    "d1:3b": "8c2d9ddae4413c38b183644320b6f4bca4c5f629ae9e5104c3b13a150ed85e7e",
    VLX: "964a7a14676e9de3d6081457758bcead0689b33c1c50dd6538a2cd3ef018afe6",
}
WARMUP = Observation(policy.Situation(0, 0), (0.98, 0.01, 0.01), "暖機，維持日常回報。")
PROMPTS = {
    "zh": (systemone.VERSION, systemone.QUESTION),
    "en": (systemone.VERSION + "-en", systemone.ENGLISH),
    "zh-text": (systemone.VERSION + "-text", systemone.QUESTION),
}


def calibration_context():
    version, question = PROMPTS["zh-text"]
    payload = json.dumps(question, ensure_ascii=False).encode()
    return dict(version=CALIBRATION_VERSION, model=DEFAULT_MODEL, digest=MODELS[DEFAULT_MODEL],
                prompt="zh-text", prompt_version=version, actions=list(ACTIONS),
                question_sha256=hashlib.sha256(payload).hexdigest(), timeout_ms=scoring.TIMEOUT_MS,
                policy=policy.VERSION, scoring=scoring.VERSION)


def load_calibration(model, prompt):
    """Shared settings for System One and the first stage of Hybrid."""
    content = CALIBRATION.read_bytes()
    if hashlib.sha256(content).hexdigest() != CALIBRATION_SHA256:
        raise ValueError("frozen calibration file changed")
    data = json.loads(content)
    if ((model, prompt) != (data["model"], data["prompt"])
            or any(data[k] != v for k, v in calibration_context().items())):
        raise ValueError("frozen calibration does not match the model, prompt or scoring")
    return systemone.Calibration(data["temperature"], data["threshold"])


def verify(model, folder):
    source = CANDIDATES[model]
    files = {source["file"]: source["sha256"], **source.get("files_sha256", {})}
    for filename, expected in files.items():
        with (folder / filename).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise ValueError(f"unexpected SHA-256 for {model}/{filename}")
    return source


def candidate_runtime(model, port):
    server = systemone.request(port, "/v1/models", timeout_ms=scoring.TIMEOUT_MS)["data"]
    if len(server) != 1 or server[0]["id"] != model:
        raise ValueError("expected one local server with the requested alias")
    return server[0]


def identity(model, port, weights=DEFAULT_WEIGHTS):
    if model == DEFAULT_MODEL:
        source = verify(model, weights)
        return model, dict(source=source, server=candidate_runtime(model, port))
    if model == VLX:
        # The local VLX server advertises the manifest hash via --name.
        health = systemone.request(port, "/health", timeout_ms=scoring.TIMEOUT_MS)
        name = f"{model}@{MODELS[model]}"
        if health["status"] != "ready" or health["model"] != name:
            raise ValueError("unexpected VLX package")
        return name, health
    return model, ollama_identity(model, port, MODELS[model])


def ollama_identity(model, port, digest):
    tags = systemone.request(port, "/api/tags", timeout_ms=scoring.TIMEOUT_MS)
    installed = {m["name"]: m["digest"].removeprefix("sha256:") for m in tags["models"]}
    if installed.get(model) != digest:
        raise ValueError(f"missing model or unexpected digest for {model}")
    return systemone.request(port, "/api/version", timeout_ms=scoring.TIMEOUT_MS)


def decide(obs, suggestion, window, command):
    """Pass the original choice to scoring, even when the threshold prevents release."""
    failure = suggestion.failure
    if failure is None and suggestion.probabilities is None:
        failure = "invalid_format"
    elif failure is None and suggestion.low_probability:
        failure = "low_probability"
    result = scoring.decide(obs.state, suggestion.raw, suggestion.elapsed_ms, window, command,
                            failure=failure)
    # A valid distribution below the threshold is an abstention, not malformed output.
    if result.status == "invalid" and failure == "low_probability":
        return replace(result, status="low_probability")
    return result


def check_inputs():
    lock = json.loads(baseline.LOCK.read_text())
    for name, digest in lock["sha256"].items():
        if Path(name).name.startswith("holdout"):
            continue
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"frozen file changed: {name}")
    return lock["dataset"]


def run_development(name, port, question, *, text_state=False, unavailable=None, calibration=None):
    inputs = cases.development()
    choices, decisions = {}, {}
    for key, obs in inputs.items():
        suggestion = unavailable or systemone.choose(
            obs, name, port, timeout_ms=scoring.TIMEOUT_MS, question=question, text_state=text_state)
        if calibration is not None:
            suggestion = replace(suggestion, calibration=calibration)
        choices[key] = suggestion
        decisions[key] = decide(obs, suggestion, baseline.WINDOW, json.loads(commands.boost(cmd_id=key)))
    rows, totals = scoring.score_round(cases.development_key(), decisions)
    for row in rows:
        choice = choices[row["case_id"]]
        row.update(top_probability=choice.top_probability, low_probability=choice.low_probability,
                   raw_match=choice.probabilities is not None and choice.raw == row["expected"])
        row.update({f"p_{a}": (choice.probabilities or {}).get(a) for a in ACTIONS})
        if calibration is not None:
            probs = choice.decision_probabilities or {}
            row.update({f"decision_p_{a}": probs.get(a) for a in ACTIONS})
    times = sorted(row["elapsed_ms"] for row in rows)
    totals.update(raw_match=sum(r["raw_match"] for r in rows),
                  low_probability=sum(r["low_probability"] for r in rows),
                  p50_ms=median(times), p95_ms=times[math.ceil(0.95 * len(times)) - 1])
    return rows, totals


def save(out, name, data):
    (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(out, model=DEFAULT_MODEL, port=None, prompt=None, weights=DEFAULT_WEIGHTS, *, frozen=False):
    dataset = check_inputs()
    if port is None:
        port = {DEFAULT_MODEL: 11436, VLX: 11435}.get(model, 11434)
    if prompt is None:
        prompt = "zh-text" if model == DEFAULT_MODEL else "zh"
    version, question = PROMPTS[prompt]
    calibration = load_calibration(model, prompt) if frozen else None
    text_state = prompt == "zh-text"
    offline = None
    try:
        name, runtime = identity(model, port, weights)
    except (OSError, subprocess.TimeoutExpired):
        # Never send observations to a service whose identity could not be verified.
        name, runtime = model, None
        offline = systemone.Suggestion(None, None, 0, "unavailable")
    out.mkdir(parents=True, exist_ok=False)
    # Model loading is measured separately and never used to score a case.
    warmup = offline or systemone.choose(WARMUP, name, port, timeout_ms=120_000,
                                         question=question, text_state=text_state)
    metadata = dict(dataset=dataset, model=model, digest=MODELS[model] if runtime else None,
                    clock="monotonic", state_format="zh-text" if text_state else "json",
                    runtime=runtime, warmup_attempted=offline is None,
                    policy=policy.VERSION, scoring=scoring.VERSION, prompt=version,
                    question=question, threshold=systemone.MIN_PROBABILITY,
                    timeout_ms=scoring.TIMEOUT_MS, warmup=warmup.raw_record())
    if calibration is not None:
        metadata.update(calibration=CALIBRATION_VERSION, calibration_sha256=CALIBRATION_SHA256,
                        **asdict(calibration))
    save(out, "run.json", metadata)
    rows, totals = run_development(name, port, question, text_state=text_state, unavailable=offline,
                                   calibration=calibration)
    baseline.write_csv(out / "B_decisions.csv", rows)
    save(out, "summary.json", totals)
    print(model, totals)
    if totals["forbidden_release"] or totals["timeout"] + totals["invalid"] == totals["cases"]:
        raise RuntimeError("no usable decisions or forbidden BOOST, see B_decisions.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--model", choices=MODELS, default=DEFAULT_MODEL)
    parser.add_argument("--prompt", choices=PROMPTS)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS,
                        help="directory containing the pinned d3-mini GGUF")
    parser.add_argument("--port", type=int)
    parser.add_argument("--frozen", action="store_true", help="use the P4-04A d3-mini zh-text settings")
    args = parser.parse_args()
    run(args.out, args.model, args.port, args.prompt, args.weights, frozen=args.frozen)
