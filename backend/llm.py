"""P4-05. One local Qwen generation for offline comparison only."""
import subprocess
import time
from dataclasses import dataclass

from . import systemone
from .decisions import ACTIONS, Observation

VERSION = "handover-qwen-v2"
OPTIONS = dict(temperature=0, seed=42, top_k=1, top_p=1.0, num_ctx=1024, num_predict=16)
INSTRUCTIONS = "\n".join([
    systemone.QUESTION["instructions"],
    *(f"{a}：{systemone.QUESTION['criteria'][a]}" for a in ACTIONS),
    "只輸出 KEEP、BOOST 或 REVIEW 其中一個英文單字。不要解釋。",
])


@dataclass(frozen=True)
class Generation:
    raw: str | None
    elapsed_ms: float
    failure: str | None


def choose(obs: Observation, model: str, port: int, *, timeout_ms: float):
    start = time.monotonic_ns()
    payload = dict(model=model, stream=False, system=INSTRUCTIONS, prompt=systemone.describe(obs),
                   options=OPTIONS)
    raw = failure = None
    try:
        response = systemone.request(port, "/api/generate", payload, timeout_ms=timeout_ms)
        if (response["model"] != model or "error" in response or response["done"] is not True
                or response["done_reason"] != "stop" or not isinstance(response["response"], str)):
            raise ValueError("incomplete or unexpected generation")
        choice = response["response"].strip()
        if choice not in ACTIONS:
            raise ValueError("expected exactly one action")
        raw = choice
    except (TimeoutError, subprocess.TimeoutExpired):
        failure = "timeout"
    except OSError:
        failure = "unavailable"
    except (KeyError, TypeError, ValueError, RecursionError):
        failure = "invalid_format"
    elapsed_ms = (time.monotonic_ns() - start) / 1_000_000
    if elapsed_ms >= timeout_ms:
        failure = "timeout"
    return Generation(raw, elapsed_ms, failure)
