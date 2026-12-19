"""Check P2-06/07 in QEMU and replay the verified responses for P2-09."""

import csv
import json
import sys
from pathlib import Path

from .commands import POLICY, TIMELINE
from .verify_tracking import verify as verify_tracking


def check(name, cases, lines, out):
    rows = []
    original = None
    for (case, now, request, expected), line in zip(cases, lines, strict=True):
        (_, group, run, cycle, end, observed_now, payload, actual,
         interval, restore, reply) = line.split(maxsplit=10)
        if (group != name or (int(run), int(cycle), int(end)) != (7, 412, 60000)
                or int(observed_now) != now or payload != request):
            raise ValueError(f"unexpected command input at {name}/{case}")
        cmd = json.loads(request)
        # Each policy case is independent. The timeline has one application at 63,200.
        start = now if expected == "apply" else None
        if name == "timeline":
            start = 63200
        deadline = start + 30000 if start is not None else 0
        target = 1000 if now < deadline else 5000
        rejected = expected == "reject"
        ack = dict(cmd_id=cmd["cmd_id"], run_id=cmd["run_id"],
                   status="rejected" if rejected else "applied",
                   interval_ms=target if rejected else 1000,
                   uptime_ms=now if rejected else start)
        if expected == "apply":
            original = reply
        passed = (expected == actual and int(interval) == target and int(restore) == deadline
                  and json.loads(reply) == ack and (expected != "replay" or reply == original))
        rows.append(dict(case=case, uptime_ms=now, active_run_id=run, last_complete_cycle=cycle,
                         cycle_end_ms=end, **cmd,
                         expected=expected, actual=actual, report_interval_ms=int(interval),
                         restore_ms=int(restore), remaining_ms=max(0, int(restore) - now),
                         ack=reply, passed=passed))

    with (out / f"command_{name}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    failed = [r["case"] for r in rows if not r["passed"]]
    if failed:
        raise ValueError(f"command {name} mismatch: {failed}")
    return rows


def verify(out):
    log = (out / "console.log").read_text()
    if "PROJECT EXECUTION SUCCESSFUL" not in log:
        raise ValueError("missing Ztest success")
    groups = {"policy": [], "timeline": []}
    for line in log.splitlines():
        if line.startswith("COMMAND "):
            group = line.split()[1]
            if group not in groups:
                raise ValueError(f"unexpected command group: {group}")
            groups[group].append(line)
    policy = check("policy", POLICY, groups["policy"], out)
    timeline = check("timeline", TIMELINE, groups["timeline"], out)
    print(f"P2-06/P2-07 PASS: {len(POLICY)} cases, {len(TIMELINE)} events, "
          "one application at 63200 ms, restoration at 93200 ms.")
    verify_tracking(out, policy, timeline)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
