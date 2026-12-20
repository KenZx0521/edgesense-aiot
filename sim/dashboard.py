"""P3-06: two board cycles and one duplicated synthetic cycle."""
import json
from datetime import UTC, datetime, timedelta

from backend.store import connect, ingest, register
from .checks import OUT, telemetry
from .trace import request


def duplicate(db):
    if not db.execute("SELECT 1 FROM runs WHERE device_id='demo-01' AND run_id=301").fetchone():
        register(db, "demo-01", 301, "simulation", 1000)
    start = datetime(2026, 12, 19, 8, 31, tzinfo=UTC)
    topic = "edgesense/v1/demo-01/"
    for seq in range(1, 61):
        ms = seq * 1000 + (seq - 1) * 12
        msg = telemetry(301, seq, uptime_ms=ms, interval_ms=1012 if seq > 1 else 1000)
        ingest(db, topic+"telemetry", msg, start+timedelta(milliseconds=ms))
    cycle = dict(run_id=301, seq=61, cycle_id=1, uptime_ms=60710, historical=False,
                 complete=True, missing_count=0, missing_seconds=[], feature_version=1,
                 features=[x for value in range(1, 7) for x in (value, 0, value, value)])
    first = ingest(db, topic+"cycle", cycle, start+timedelta(milliseconds=60710))
    assert not ingest(db, topic+"cycle", cycle, start+timedelta(milliseconds=60810))
    count = db.execute("""SELECT count(*) AS n FROM events WHERE device_id='demo-01'
                          AND run_id=301 AND kind='cycle'""").fetchone()["n"]
    assert count == 1
    return dict(first_inserted=first, duplicate_inserted=False, rows=count, payload=cycle)


def verify():
    with connect() as db, db.transaction():
        resend = duplicate(db)
    cases = []
    for device, run, number, seq, source, actual, expected, gaps in [
        ("h753zi", 5, 2, 71, "board", 5049, 5000, []),
        ("h753zi", 5, 1, 53, "board", 5001, 5000, [24]),
        ("demo-01", 301, 1, 61, "simulation", 1012, 1000, []),
    ]:
        path = f"/v1/devices/{device}/runs/{run}"
        cycle = request(f"{path}/cycles/{number}")
        raw = request(f"{path}/events/{seq}")
        sample = request(f"{path}/events/{cycle['telemetry_seq']}")
        assert cycle["payload"] == raw["payload"]
        assert sample["payload"]["interval_ms"] == actual == cycle["actual_ms"]
        assert cycle["source"] == raw["source"] == source
        assert cycle["expected_ms"] == expected and raw["payload"]["missing_seconds"] == gaps
        assert cycle["skip_reason"] == ("missing_frames" if gaps else None)
        cases.append(dict(cycle=cycle, raw=raw, sample=sample))
    (OUT / "dashboard.json").write_text(json.dumps(dict(resend=resend, cases=cases), indent=2) + "\n")
    print("Dashboard source cases PASS")


if __name__ == "__main__":
    verify()
