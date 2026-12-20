"""P4-07. Inject HTTP faults while a separate MQTT subscriber commits new data."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from backend.authorization import Source
from backend.review import review
from backend.store import connect, register
from models.baseline import write_csv
from replay.verify_commands import verify
from scripts.check_routing import Probe
from .checks import OUT, telemetry
from .load import client_for

DEVICE = "sim-001"
RUN = 7
ROOT = f"http://api:8000/v1/devices/{DEVICE}/runs/{RUN}"


class Fault(Probe):
    def do_POST(self):
        self.server.started.set()
        # Keep the model request outstanding until the new event is visible via GET.
        if not self.server.received.wait(1.5):
            self.send_error(504)
            return
        super().do_POST()


def get(path):
    until = time.monotonic() + 1
    while True:
        try:
            with urlopen(ROOT + path, timeout=1) as response:
                return json.load(response)
        except HTTPError as e:
            if e.code != 404 or time.monotonic() >= until:
                raise
            time.sleep(.01)


def exercise(db, client, server, pool):
    def send(kind, data):
        info = client.publish(f"edgesense/v1/{DEVICE}/{kind}", json.dumps(data), qos=1)
        info.wait_for_publish(1)
        if not info.is_published():
            raise RuntimeError("no PUBACK")

    register(db, DEVICE, RUN, "simulation")
    send("status", dict(online=True))
    rows, records = [], []
    for cycle, (probe, reason) in enumerate([
        ("first_down", "unavailable"), ("first_slow", "timeout"),
        ("bad_scores", "invalid_format"), ("high", "BOOST"),
        ("offline_during_inference", "offline"),
    ], 1):
        seq = 2 * cycle - 1
        source = Source(DEVICE, RUN, cycle, seq)
        send("cycle", dict(seq=seq, run_id=RUN, cycle_id=cycle, uptime_ms=60000*cycle,
                           complete=True, missing_count=0, missing_seconds=[],
                           feature_version=1, features=[1.] * 24))
        if get(f"/cycles/{cycle}")["seq"] != seq:
            raise RuntimeError("missing source")
        # Isolate the decision service from the leakage classifier.
        db.execute("""INSERT INTO predictions(device_id,run_id,seq,model_version,scores,prediction)
                      VALUES (%s,%s,%s,'S5-fixture','[0.1,0.8,0.1]',1)""", (DEVICE, RUN, seq))
        server.probe = "high" if probe == "offline_during_inference" else probe
        server.paths, server.states = [], []
        server.started, server.received = threading.Event(), threading.Event()
        pending = pool.submit(review, db, source, "請多留半分鐘細節", port=server.server_port)
        if not server.started.wait(1):
            raise RuntimeError("model was not called")
        if probe == "offline_during_inference":
            send("status", dict(online=False))
        send("telemetry", telemetry(RUN, seq+1, cycle_id=cycle+1, uptime_ms=60000*cycle+1000, sec=0))
        event = get(f"/events/{seq+1}")
        if pending.done() or event["kind"] != "telemetry" or event["seq"] != seq+1:
            raise RuntimeError("receive/query did not complete during inference")
        server.received.set()
        result = pending.result(timeout=3)
        [saved] = get(f"/cycles/{cycle}/advice")
        records.append(saved)
        final = "BOOST" if probe == "high" else "REVIEW"
        if (saved["record"] != json.loads(json.dumps(result)) or result["final"] != final
                or result["reason"] != reason or result["published"] or saved["seq"] != seq):
            raise RuntimeError(result)
        rows.append(dict(probe=probe, advice_id=saved["advice_id"], received_seq=event["seq"],
                         queried_during_inference=True, **{k: result[k] for k in (
                             "device_id", "run_id", "cycle_id", "seq", "raw", "status", "reason",
                             "final", "elapsed_ms", "published")}))
    if db.execute("SELECT * FROM commands").fetchall():
        raise RuntimeError("unexpected commands")
    (OUT / "advice.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    write_csv(OUT / "transitions.csv", rows)


def run():
    verify(OUT)  # Re-parse firmware events and reconcile P2 timeouts and late replies.
    with ExitStack() as stack, connect() as db, ThreadPoolExecutor(1) as pool:
        client, ready = client_for(DEVICE, stack)
        if not ready.wait(5):
            raise RuntimeError("MQTT unavailable")
        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Fault))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        exercise(db, client, server, pool)
    print("P4-07 PASS: five concurrent MQTT writes and API reads, four reviews, zero commands")


if __name__ == "__main__":
    run()
