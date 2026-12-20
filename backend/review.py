"""One-shot offline decision worker. No MQTT client, retries or pending publications."""
import argparse
import json
from dataclasses import asdict, replace
from uuid import uuid4

from psycopg.types.json import Jsonb

from models import scoring
from models.systemone import DEFAULT_MODEL, PROMPTS, load_calibration
from . import policy, rules, systemone
from .authorization import Source, authorize, data_issue
from .decisions import Observation, Window
from .store import connect


def snapshot(db, source, note):
    # Re-read the current registration, cycle and live status after inference.
    # Age since SQL receipt is a lower bound. Only the MCU knows the exact TTL.
    row = db.execute("""
        SELECT c.*, ceil(extract(epoch FROM clock_timestamp()-c.received_at)*1000)::bigint age,
            (SELECT run_id FROM runs WHERE device_id=c.device_id ORDER BY ordinal DESC LIMIT 1) current_run,
            (SELECT cycle_id FROM cycle_trace WHERE device_id=c.device_id AND run_id=c.run_id
             AND NOT coalesce((payload->>'historical')::boolean,false)
             ORDER BY seq DESC LIMIT 1) current_cycle,
            (SELECT (payload->>'online')::boolean FROM device_status WHERE device_id=c.device_id
             AND NOT coalesce((payload->>'historical')::boolean,false)
             ORDER BY received_at DESC LIMIT 1) online,
            (SELECT CASE WHEN count(*)=count(prediction) THEN count(*) FILTER (WHERE prediction>0) END
             FROM (SELECT prediction FROM diagnostics WHERE device_id=c.device_id AND run_id=c.run_id
                   AND seq<=c.seq AND skip_reason IS NULL ORDER BY seq DESC LIMIT 3) h) alerts,
            (SELECT cmd_id FROM command_events WHERE device_id=c.device_id AND run_id=c.run_id
             AND status='sent' AND (payload->>'cycle_id')::bigint=c.cycle_id LIMIT 1) used,
            (SELECT status='applied' FROM command_events WHERE device_id=c.device_id AND run_id=c.run_id
             AND status IN ('applied','restored') ORDER BY (payload->>'uptime_ms')::bigint DESC LIMIT 1) active
        FROM diagnostics c WHERE device_id=%s AND run_id=%s AND seq=%s AND cycle_id=%s
        """, (source.device_id, source.run_id, source.seq, source.cycle_id)).fetchone()
    if not row:
        raise ValueError("missing source cycle")
    payload = row["payload"]
    state = policy.Situation(row["prediction"], row["alerts"], complete=payload["complete"],
                             online=row["online"] is True, historical=payload.get("historical", False),
                             registered=row["source"] != "unknown", injected=row["source"] == "injection")
    obs = Observation(state, tuple(row["scores"]) if row["scores"] else None, note)
    window = Window(row["current_run"], row["current_cycle"], row["age"], row["used"], bool(row["active"]))
    return obs, window, row["model_version"]


def review(db, source, note, *, strategy="SystemOne", port=11436):
    if strategy not in ("SystemOne", "rules"):
        raise ValueError("unknown decision strategy")
    key = uuid4()
    obs, _, classifier = snapshot(db, source, note)
    prompt, question = PROMPTS["zh-text"]
    if reason := data_issue(obs):
        choice = systemone.Suggestion(None, None, 0, reason)
    elif strategy == "SystemOne":
        calibration = load_calibration(DEFAULT_MODEL, "zh-text")
        choice = systemone.choose(obs, DEFAULT_MODEL, port, timeout_ms=scoring.TIMEOUT_MS,
                                  question=question, text_state=True)
        choice = replace(choice, calibration=calibration)
    else:
        choice = rules.choose(obs)
        reason = choice.reason

    current, window, current_version = snapshot(db, source, note)
    command = source.command(key.hex)
    decision = authorize(source, current, choice, window, command)
    if decision.status == "ok" and (current != obs or classifier != current_version):
        decision = replace(decision, status="blocked", final="REVIEW", failure="changed_input")
    record = dict(**asdict(source), strategy=strategy, classifier=classifier,
                  policy=policy.VERSION, input=obs.payload(), current=current.payload(),
                  window=asdict(window), model=DEFAULT_MODEL if strategy == "SystemOne" else rules.VERSION,
                  prompt=prompt if strategy == "SystemOne" else None,
                  suggestion=asdict(choice), **asdict(decision),
                  reason=decision.failure or (decision.boost_forbidden if decision.status == "blocked"
                                               else reason or decision.final), published=False)
    db.execute("INSERT INTO advice (advice_id, device_id, run_id, seq, record) VALUES (%s,%s,%s,%s,%s)",
               (key, source.device_id, source.run_id, source.seq, Jsonb(record)))
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("run", type=int)
    parser.add_argument("cycle", type=int)
    parser.add_argument("seq", type=int)
    parser.add_argument("note")
    parser.add_argument("--strategy", choices=["SystemOne", "rules"], default="SystemOne")
    args = parser.parse_args()
    with connect() as db:
        result = review(db, Source(args.device, args.run, args.cycle, args.seq), args.note,
                        strategy=args.strategy)
        print(json.dumps(result, ensure_ascii=False))
