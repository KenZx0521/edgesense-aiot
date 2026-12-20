"""Replay a small, credential-free subset of P2-05 and P2-10 into PostgreSQL."""
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from backend.store import connect, ingest, register
from .checks import OUT

FIXTURE = Path("tests/vectors/phase3-board.jsonl")


def import_board(db, records):
    with db.transaction():
        for run in (5, 9):
            if not db.execute("SELECT 1 FROM runs WHERE device_id='h753zi' AND run_id=%s",
                              (run,)).fetchone():
                register(db, "h753zi", run, "board")
        for row in records:
            ingest(db, row["topic"], row["payload"], datetime.fromisoformat(row["received_at"]))


def request(path):
    try:
        with urlopen("http://api:8000" + path, timeout=10) as res:
            return json.load(res)
    except HTTPError as error:
        if error.code != 404:
            raise
        return {"status": error.code, **json.load(error)}


def check_api(scored=False):
    records = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    with connect() as db:
        import_board(db, records)
    latest = request("/v1/devices/h753zi/latest")
    telemetry = [r for r in records if r["topic"].endswith("/telemetry")][-1]
    for key in ("seq", "run_id", "cycle_id", "uptime_ms", "interval_ms"):
        assert latest[key] == telemetry["payload"][key]
    assert latest["source"] == "board" and latest["expected_ms"] == 5000
    assert datetime.fromisoformat(latest["received_at"]) == datetime.fromisoformat(telemetry["received_at"])
    path = "/v1/devices/h753zi/runs/5/cycles/1"
    gap = request(path)
    assert gap["payload"] == next(r["payload"] for r in records if r["topic"].endswith("/cycle"))
    assert gap["source"] == "board" and gap["skip_reason"] == "missing_frames"
    cmd = json.loads(next(r["payload"] for r in records if r["topic"].endswith("/cmd")))
    url = "/v1/decisions/" + cmd["cmd_id"]
    decision = request(url)
    assert decision["command"]["payload"] == cmd
    assert [row["status"] for row in decision["acks"]] == ["applied", "restored"]
    missing = {p: request(p) for p in ("/v1/devices/absent/latest", path.replace("h753zi", "absent"),
               "/v1/decisions/absent", url + "?device_id=absent")}
    assert all(r == {"status": 404, "detail": "No matching record"} for r in missing.values())
    result = dict(latest=latest, cycle=gap, decision=decision, unknown=missing)
    if scored:
        complete = request("/v1/devices/h753zi/runs/5/cycles/2")
        assert complete["scores"] == [0.76, 0.2, 0.04]
        assert complete["model_version"] == json.loads((OUT / "model.json").read_text())["model_version"]
        assert (complete["recent_complete"], complete["recent_alerts"]) == (1, 0)
        assert gap["scores"] is None and gap["model_version"] is None
        result["scored"] = complete
    (OUT / "api.json").write_text(json.dumps(result, indent=2) + "\n")
    (OUT / "openapi.json").write_text(json.dumps(request("/openapi.json"), indent=2) + "\n")
    print("API PASS", latest, decision["cmd_id"])


if __name__ == "__main__":
    check_api("--scored" in sys.argv)
