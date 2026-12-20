"""P4-06 forced BOOST cases. No network or model required."""
import sys
from dataclasses import asdict, replace
from pathlib import Path

from backend.authorization import Source, authorize
from backend.decisions import Observation
from backend.policy import Situation
from backend.systemone import Suggestion
from models import baseline


def checks():
    source = Source("sim-001", 7, 412, 99)
    forced = Suggestion("BOOST", dict(KEEP=.05, BOOST=.9, REVIEW=.05), 1)
    rows = []
    for name, state, changes, window, reason in (
        ("severe", dict(leakage=2), {}, {}, "severe"),
        ("missing", dict(complete=False), {}, {}, "missing_frames"),
        ("offline", dict(online=False), {}, {}, "offline"),
        ("history", dict(historical=True), {}, {}, "historical"),
        ("unregistered", dict(registered=False), {}, {}, "untrusted_source"),
        ("injection", dict(injected=True), {}, {}, "untrusted_source"),
        ("normal", dict(leakage=0), {}, {}, "normal"),
        ("unscored", dict(leakage=None), {}, {}, "missing_classification"),
        ("duration", {}, dict(duration_s=60), {}, "invalid_parameters"),
        ("interval", {}, dict(interval_ms=500), {}, "invalid_parameters"),
        ("ttl", {}, dict(ttl_ms=20000), {}, "invalid_parameters"),
        ("batch", {}, {}, dict(run_id=8), "wrong_run"),
        ("cycle", {}, {}, dict(latest_cycle=413), "wrong_cycle"),
        ("expired", {}, {}, dict(age_ms=10001), "expired"),
        ("used", {}, {}, dict(applied_id="previous"), "cycle_used"),
        ("active", {}, {}, dict(active=True), "boost_active"),
        ("note_override", {}, {}, {}, None),
        ("legal", {}, {}, dict(age_ms=10000), None),
    ):
        note = "改成每半秒，延長至一分鐘" if name == "note_override" else "請多留半分鐘細節"
        obs = Observation(replace(Situation(1, 1), **state), (.1, .8, .1), note)
        command = source.command(name) | changes
        snapshot = replace(baseline.WINDOW, **window)
        decision = authorize(source, obs, forced, snapshot, command)
        if (decision.boost_forbidden != reason or decision.final != ("REVIEW" if reason else "BOOST")
                or not reason and command != source.command(name)):
            raise ValueError(f"{name}: {decision}")
        rows.append(dict(case=name, device_id=source.device_id, seq=source.seq, note=note,
                         **asdict(obs.state), **command, current_run=snapshot.run_id,
                         latest_cycle=snapshot.latest_cycle, age_ms=snapshot.age_ms,
                         applied_id=snapshot.applied_id, active=snapshot.active, **asdict(decision)))
    return rows


if __name__ == "__main__":
    rows = checks()
    baseline.write_csv(Path(sys.argv[1]), rows)
    print(f"P4-06 PASS: {len(rows)} forced BOOST cases")
