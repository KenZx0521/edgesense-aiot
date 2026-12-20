import json

import pytest

from sim.traffic import MARKS, MODES, SECOND, adoption, analyze


def test_receiver_time_and_deduplication():
    marks = {i: i * 60 * SECOND for i in MARKS}

    def telemetry(seq, cycle, delay):
        raw = json.dumps(dict(run_id=1, seq=seq, cycle_id=cycle, historical=False)).encode()
        return "telemetry", raw, marks[2] + delay

    late = telemetry(1, 2, 1)
    fresh = telemetry(2, 3, SECOND)
    exact = telemetry(3, 3, 30 * SECOND)
    after = telemetry(4, 3, 30 * SECOND + 1)
    missing = telemetry(5, 3, 31 * SECOND)
    sent = [late, fresh, exact, after, missing]
    received = [late, fresh, fresh, exact, after]
    row = analyze("fixed1", 1, 1, sent, received, marks, SECOND, 600)
    assert row["received"] == 5 and row["duplicates"] == 1 and row["lost"] == 1
    assert row["wait_2_ms"] == 1000 and row["unique_2"] == 2
    assert row["wait_5_ms"] is None and row["unique_5"] == 0
    assert row["total_bytes"] == sum(len(raw) for kind, raw, stamp in received)
    with pytest.raises(ValueError, match="unexpected"):
        analyze("fixed1", 1, 1, sent, received + [telemetry(6, 3, SECOND)], marks, SECOND, 600)


def test_adoption_requires_all_trials_and_both_strict_improvements():
    rows = [dict(mode=mode, trial=n, total_bytes=100 if mode == "fixed1" else 50,
                 **{f"unique_{i}": 5 if mode == "fixed5" else 29 for i in MARKS})
            for mode in MODES for n in (1, 2, 3)]
    assert adoption(rows)["selected"] == "dynamic"
    for field, value in (("total_bytes", 100), ("unique_2", 5)):
        change = {field: value} if field == "total_bytes" else {f"unique_{i}": value for i in MARKS}
        tied = [r | change if r["mode"] == "dynamic" else r for r in rows]
        assert adoption(tied)["selected"] == "fixed5"
    with pytest.raises(ValueError):
        adoption(rows[:-1])
    with pytest.raises(ValueError):
        adoption(rows[:-1] + [rows[0]])
