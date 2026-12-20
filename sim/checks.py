"""Small, transaction-isolated PostgreSQL acceptance fixtures."""
import json
import sys
from pathlib import Path

from backend.store import connect, ingest, register

OUT = Path("/evidence")


def telemetry(run, seq, **changes):
    return dict({"run_id": run, "seq": seq, "cycle_id": 1, "uptime_ms": seq * 1000,
                 "sec": (seq - 1) % 60, "interval_ms": 1000, "historical": False,
                 "means": [1, 2, 3, 4, 5, 6]}, **changes)


def identity(db):
    inputs = []
    for device, run in (("alpha", 101), ("beta", 102), ("beta", 101), ("alpha", 102)):
        register(db, device, run, "simulation", 1000)
        data = telemetry(run, 1)
        gap = dict(run_id=run, seq=2, cycle_id=1, uptime_ms=60000, complete=False,
                   missing_count=1, missing_seconds=[24])
        for kind, message in (("telemetry", data), ("cycle", gap)):
            inputs.append((f"edgesense/v1/{device}/{kind}", message))
    for status, ms, interval in (("applied", 61000, 1000), ("restored", 91000, 5000)):
        inputs.append(("edgesense/v1/alpha/ack", dict(cmd_id="p301", run_id=101, status=status,
                                                     uptime_ms=ms, interval_ms=interval)))
    for expected in [True, False]:
        for topic, message in inputs:
            assert ingest(db, topic, message) is expected
    events = db.execute("""SELECT device_id,run_id,seq,kind FROM events
        WHERE device_id IN ('alpha','beta') ORDER BY 1,2,3""").fetchall()
    acks = db.execute("""SELECT cmd_id,status FROM command_events
        WHERE cmd_id='p301' ORDER BY status""").fetchall()
    assert len(events) == 8
    assert [a["status"] for a in acks] == ["applied", "restored"]
    return dict(inputs=inputs, attempts=20, expected_events=8, expected_acks=2,
                events=events, acks=acks)


def ordering(db):
    for run in (9, 4):
        register(db, "gamma", run, "simulation", 1000)
    steps = []
    # run, seq, historical, latest, gap, stored across both runs
    for run, seq, history, latest, gap, count in [
        (4, 1, False, 1, [], 1), (4, 4, False, 4, [[2, 3]], 2),
        (4, 4, False, 4, [[2, 3]], 2), (4, 2, False, 4, [[3, 3]], 3),
        (4, 3, True, 4, [], 4), (4, 5, True, 4, [], 5), (9, 6, False, 4, [], 6)
    ]:
        message = telemetry(run, seq, historical=history)
        new = ingest(db, "edgesense/v1/gamma/telemetry", message)
        state = db.execute("SELECT * FROM latest WHERE device_id='gamma'").fetchone()
        holes = db.execute("""SELECT first_seq,last_seq FROM gaps
            WHERE device_id='gamma' AND run_id=4 ORDER BY first_seq""").fetchall()
        rows = db.execute("""SELECT run_id,seq FROM events WHERE device_id='gamma'
            ORDER BY run_id,seq""").fetchall()
        assert [list(h.values()) for h in holes] == gap
        assert (state["run_id"], state["seq"], len(rows)) == (4, latest, count)
        steps.append(dict(message=message, inserted=new, latest=state, gaps=holes, history=rows))
    assert not db.execute("SELECT * FROM commands WHERE device_id='gamma'").fetchall()
    return steps


if __name__ == "__main__":
    name = sys.argv[1]
    with connect() as db, db.transaction(force_rollback=True):
        result = {"identity": identity, "ordering": ordering}[name](db)
        path = OUT / (name + ".json")
        path.write_text(json.dumps(result, default=str, indent=2) + "\n")
        print(name, "PASS", path)
