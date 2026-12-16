"""P0-05. Local synthetic requests only. No MQTT client or device connection."""

import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DECISION = "d1-omni:600m"
COMPARISON = "qwen2.5:1.5b"
DIGESTS = {
    DECISION: "1ba59f63e8363dbec439b18fd03eec16aadfecee48c445f1283dabd00c612ca3",
    COMPARISON: "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
}
ACTIONS = {"KEEP": "Maintain", "BOOST": "Report faster", "REVIEW": "Ask operator"}


def check_decision(result):
    action = result["answers"]["action"]
    probs = action["probabilities"]
    if (
        action["choice"] not in ACTIONS
        or not isinstance(probs, dict)
        or probs.keys() != ACTIONS.keys()
        or not all(type(p) in (int, float) and 0 <= p <= 1 for p in probs.values())
    ):
        raise ValueError("Invalid System One choice or probabilities")


def check_comparison(result):
    text = result.get("response")
    if result.get("done") is not True or not isinstance(text, str) or not text.strip():
        raise ValueError("Incomplete or empty generation")


def request(endpoint, file, payload=None):
    path = Path(os.environ["OUT"]) / file
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request("http://127.0.0.1:11434" + endpoint, data, {"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=300) as response:
            raw = response.read()
    except HTTPError as exc:
        path.write_bytes(exc.read())
        raise
    path.write_bytes(raw)
    return json.loads(raw)


def main():
    tags = request("/api/tags", "model-tags.json")
    installed = {m["name"]: m["digest"].removeprefix("sha256:") for m in tags["models"]}
    for name, digest in DIGESTS.items():
        if installed.get(name) != digest:
            raise ValueError(f"{name}: expected {digest}, got {installed.get(name)}")
    tests = [
        ("/v1/systemone", "decision.json", check_decision, {
            "model": DECISION,
            "state": "Pump normal. No alert.",
            "questions": {"action": {
                "type": "choice",
                "instructions": "Choose a reporting action.",
                "criteria": ACTIONS,
            }},
        }),
        ("/api/generate", "comparison.json", check_comparison, {
            "model": COMPARISON, "prompt": "Say OK", "stream": False,
        }),
    ]
    for endpoint, file, validate, payload in tests:
        start = time.monotonic()
        result = request(endpoint, file, payload)
        print(endpoint, "first_request_s", round(time.monotonic() - start, 4),
              "load_duration_ns", result.get("load_duration"))
        validate(result)
        print(endpoint, "OK")


if __name__ == "__main__":
    main()
