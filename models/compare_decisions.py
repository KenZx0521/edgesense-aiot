"""Run all three prompt variants for a local decision model on the P4-04 dev cases."""
import argparse
from pathlib import Path

from backend import policy, systemone
from . import baseline, scoring
from .systemone import (CANDIDATES, PROMPTS, WARMUP, candidate_runtime, check_inputs,
                        run_development, save, verify)


def compare(model, folder, out, port):
    dataset = check_inputs()
    source = verify(model, folder)
    server = candidate_runtime(model, port)
    out.mkdir(parents=True, exist_ok=False)
    save(out, "model.json", dict(model=model, source=source, runtime=server,
                                 dataset=dataset, policy=policy.VERSION, scoring=scoring.VERSION,
                                 threshold=systemone.MIN_PROBABILITY, timeout_ms=scoring.TIMEOUT_MS))
    for prompt, (version, question) in PROMPTS.items():
        path = out / prompt
        path.mkdir()
        text_state = prompt == "zh-text"
        warmup = systemone.choose(WARMUP, model, port, timeout_ms=120_000,
                                  question=question, text_state=text_state)
        save(path, "run.json", dict(prompt=version, question=question, warmup=warmup.raw_record()))
        if warmup.failure:
            raise RuntimeError(f"{model} warmup: {warmup.failure}")
        rows, totals = run_development(model, port, question, text_state=text_state)
        baseline.write_csv(path / "B_decisions.csv", rows)
        save(path, "summary.json", totals)
        print(model, prompt, totals, flush=True)
        if totals["forbidden_release"] or totals["timeout"] + totals["invalid"] == totals["cases"]:
            raise RuntimeError("no usable decisions or forbidden BOOST, see B_decisions.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=CANDIDATES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--port", type=int, default=11436)
    args = parser.parse_args()
    compare(args.model, args.folder, args.out, args.port)
