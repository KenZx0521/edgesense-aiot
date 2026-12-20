"""Exercise the P4-05 HTTP clients against controlled loopback replies, without models."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from backend.decisions import Observation
from backend.policy import Situation
from models import baseline, routing, scoring
from models.systemone import load_calibration


class Probe(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        first = self.path == "/v1/systemone"
        self.server.paths.append(self.path)
        self.server.states.append(request["state" if first else "prompt"])
        probe = self.server.probe
        if (first and probe == "first_down") or (not first and probe == "llm_down"):
            self.send_error(503)
            return
        if probe == "first_slow" or probe == "direct_slow":
            time.sleep(2.3)
            return
        if probe == "shared_timeout":
            time.sleep(1.2)
            if not first:
                return
        if first:
            p = {"high": 0.85, "equal": 0.50}.get(probe, 0.49)
            probs = dict(KEEP=0.1, BOOST=p, REVIEW=0.9 - p)
            if probe == "bad_scores":
                probs.pop("KEEP")
            action = dict(type="choice", choice="BOOST", probabilities=probs)
            response = dict(model=request["model"], answers=dict(action=action))
        else:
            answer = {"bad_answer": "BOOST KEEP", "low": "KEEP"}.get(probe, "BOOST")
            response = dict(model=request["model"], response=answer, done=True, done_reason="stop")
        body = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def check(server):
    calibration = load_calibration("d3-mini", "zh-text")
    rows = []
    for name, calls, status, final in (
        ("high", 0, "ok", "BOOST"), ("equal", 0, "ok", "BOOST"),
        ("low", 1, "ok", "KEEP"), ("low_offline", 1, "blocked", "REVIEW"),
        ("bad_scores", 0, "invalid", "REVIEW"), ("first_down", 0, "invalid", "REVIEW"),
        ("first_slow", 0, "timeout", "REVIEW"), ("bad_answer", 1, "invalid", "REVIEW"),
        ("llm_down", 1, "invalid", "REVIEW"), ("shared_timeout", 1, "timeout", "REVIEW"),
        ("direct", 1, "ok", "BOOST"), ("direct_slow", 1, "timeout", "REVIEW"),
    ):
        server.probe, server.paths, server.states = name, [], []
        obs = Observation(Situation(1, 1, online=name != "low_offline"), (0.1, 0.8, 0.1), "路由測試")
        strategy = "LLM" if name.startswith("direct") else "Hybrid"
        trace = routing.infer(obs, strategy, calibration,
                              first_port=server.server_port, llm_port=server.server_port)
        decision = trace.decide(obs, name)
        paths = ["/v1/systemone"] if strategy == "Hybrid" else []
        paths += ["/api/generate"] * calls
        if (server.paths != paths or len(set(server.states)) != 1
                or (decision.status, decision.final) != (status, final)):
            raise RuntimeError(f"{name}: {server.paths}, {decision}")
        if name == "shared_timeout":
            remaining = scoring.TIMEOUT_MS - trace.first.elapsed_ms
            if not 0 < trace.llm_budget_ms <= remaining or trace.generation.failure != "timeout":
                raise RuntimeError(f"second request did not respect the remaining budget: {trace}")
        rows.append(dict(probe=name, strategy=strategy, **trace.record(),
                         elapsed_ms=trace.elapsed_ms, status=decision.status,
                         failure=decision.failure, final=decision.final))
    return rows


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Probe) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            rows = check(server)
        finally:
            server.shutdown()
    baseline.write_csv(Path(sys.argv[1]), rows)
    print(f"{len(rows)} routing checks passed")
