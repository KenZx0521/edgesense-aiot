"""Audit P2-10 from the original MQTT publications, device reports and UART receipts."""

import json
import sys
from datetime import datetime
from pathlib import Path

from .commands import boost
from .h1 import table
from .provision import ROOT
from .rounds import ROUNDS
from .verify_boost import cycle_features, measure, reports
from .verify_mqtt import rows, verify_access, verify_uart


def command_pairs(dest, run):
    sent = list(rows(dest / "commands.jsonl"))
    if len(sent) != 2 * ROUNDS:
        raise ValueError("expected two publications per round")
    pairs, mids = {}, set()
    for cycle, (first, retry) in enumerate(zip(sent[::2], sent[1::2], strict=True), 1):
        cmd_id = json.loads(first["payload"])["cmd_id"]
        if not isinstance(cmd_id, str) or not cmd_id or cmd_id in pairs:
            raise ValueError(f"missing or reused command ID in round {cycle}")
        expected = boost(cmd_id=cmd_id, run_id=run, cycle_id=cycle)
        for attempt, row in enumerate((first, retry), 1):
            mid = row["puback_mid"]
            sent_at = datetime.fromisoformat(row["sent_at"])
            if (row["source"] != "manual_test" or row["topic"] != ROOT + "cmd"
                    or row["qos"] != 1 or row["retain"] is not False or row["attempt"] != attempt
                    or row["payload"] != expected or sent_at.tzinfo is None
                    or sent_at > datetime.fromisoformat(row["received_at"])
                    or type(mid) is not int or not 1 <= mid <= 65535 or mid in mids):
                raise ValueError(f"invalid command or PUBACK in round {cycle}")
            mids.add(mid)
        pairs[cmd_id] = first, retry
    return pairs


def check_round(pair, replies, source, following, telemetry, previous_end):
    first, retry = pair
    if len(replies) != 3:
        raise ValueError("expected original applied, replayed applied and restored")
    applied, replayed, restored = (row["payload"] for row in replies)
    if (applied["status"] != "applied" or applied["interval_ms"] != 1000 or replayed != applied
            or restored["status"] != "restored" or restored["interval_ms"] != 5000):
        raise ValueError("missing, rejected or changed device ACK")

    # Both clients run on this host. A second copy received before the retry
    # cannot prove that the board responded to the retry.
    sent, resent = (datetime.fromisoformat(row["sent_at"]) for row in pair)
    cycle_rx, first_rx, retry_rx, restored_rx, next_rx = (
        datetime.fromisoformat(r["received_at"]) for r in [source, *replies, following])
    if not cycle_rx <= sent <= first_rx < resent <= retry_rx < restored_rx < next_rx:
        raise ValueError("command and ACK reception order mismatch")

    cycle_end = source["payload"]["uptime_ms"]
    next_end = following["payload"]["uptime_ms"]
    start, end = applied["uptime_ms"], restored["uptime_ms"]
    if not 0 <= start - cycle_end <= 10000 or end >= next_end:
        raise ValueError("command outside the source cycle window")
    # The quiet period between boosts provides both the previous round's
    # recovery evidence and the following round's baseline.
    window = [t for t in telemetry if previous_end <= t["uptime_ms"] < next_end]
    result = measure(window, start, end)
    return dict(cycle_id=source["payload"]["cycle_id"], cmd_id=applied["cmd_id"],
                cycle_end_ms=cycle_end, sent_at=first["sent_at"], retry_at=retry["sent_at"],
                retry_delay_ms=round((resent - sent).total_seconds() * 1000, 3),
                applied_rx=replies[0]["received_at"], replay_rx=replies[1]["received_at"],
                restored_rx=replies[2]["received_at"], **result)


def verify(dest, s2, replay):
    run = int(replay.name)
    if not 3 <= run <= 0xffffffff:
        raise ValueError("invalid run ID")
    version, frames = verify_uart(dest, s2, replay, gap=False, cycles=ROUNDS + 1)
    verify_access(dest)
    features = cycle_features(s2, ROUNDS + 1)
    pairs = command_pairs(dest, run)
    replies = {cmd_id: [] for cmd_id in pairs}
    cycles, telemetry = [], []
    for kind, row in reports(dest, run, version, frames, features):
        body = row["payload"]
        if kind == "cycle":
            if body["cycle_id"] != len(cycles) + 1:
                raise ValueError("missing or out-of-order source cycle")
            cycles.append(row)
        elif kind == "telemetry":
            telemetry.append(body)
        elif kind == "ack":
            history = replies.get(body["cmd_id"])
            if history is None:
                raise ValueError("unknown command ACK")
            if row["dup"]:
                if not any(body == r["payload"] for r in history):
                    raise ValueError("unmatched duplicate ACK")
                continue
            history.append(row)
    if len(cycles) != ROUNDS + 1:
        raise ValueError("missing observation cycle")

    results, summary = [], []
    previous_end = 0
    for i, (cmd_id, pair) in enumerate(pairs.items(), 1):
        try:
            result = check_round(pair, replies[cmd_id], cycles[i - 1], cycles[i],
                                 telemetry, previous_end)
        except ValueError as error:
            raise ValueError(f"round {i} ({cmd_id}): {error}") from error
        previous_end = result["restored_ms"]
        results.append(result)
        summary.append(dict(run_id=run, **{k: v for k, v in result.items() if not isinstance(v, list)},
                            baseline_ms=result["before_ms"][-1],
                            boost_intervals=len(result["boost_intervals_ms"]),
                            after_1_ms=result["after_ms"][0], after_2_ms=result["after_ms"][1]))
    table(dest, "rounds.csv", summary)
    report = dict(run_id=run, version=version, frames=len(frames), cycles=len(cycles),
                  telemetry=len(telemetry), rounds=results)
    (dest / "rounds_summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    report = verify(*map(Path, sys.argv[1:]))
    print(f"P2-10 PASS: {len(report['rounds'])} rounds, {report['frames']} frames, "
          f"run {report['run_id']}, firmware {report['version']}.")
