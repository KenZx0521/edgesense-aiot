import json
import subprocess

import pytest

from replay import commands, verify_commands


@pytest.fixture(scope="module")
def device(tmp_path_factory):
    exe = tmp_path_factory.mktemp("commands") / "device"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-iquote", "firmware/src",
                    "tests/commands.c", "firmware/src/commands.c", "-o", exe], check=True)

    def send(payload, now=63200):
        reply = subprocess.check_output([exe, str(now)], input=payload.encode())
        return json.loads(reply) if reply else None

    return send


@pytest.mark.parametrize("case,now,payload,expected", commands.POLICY)
def test_device_policy(device, case, now, payload, expected):
    applied = expected == "apply"
    assert device(payload, now) == dict(cmd_id="c104", run_id=json.loads(payload)["run_id"],
                                        status="applied" if applied else "rejected",
                                        interval_ms=1000 if applied else 5000, uptime_ms=now)


def test_field_order_whitespace_and_full_length_id(device):
    cmd = json.loads(commands.boost(cmd_id="a" * 64))
    payload = json.dumps(dict(reversed(cmd.items())), indent=2)
    assert device(f" {payload}\r\n") == dict(cmd_id="a" * 64, run_id=7, status="applied",
                                              interval_ms=1000, uptime_ms=63200)


@pytest.mark.parametrize("payload", [
    "", "{}", commands.boost()[:-1], commands.boost() + "\0{}", commands.boost(extra=True),
    commands.boost(cmd_id=""), commands.boost(cmd_id="a" * 65), commands.boost(cmd_id='a"b'),
    commands.boost(run_id=True), commands.boost(run_id=2**32 + 7),
    commands.boost(cycle_id=412 - 2**32), commands.boost(duration_s=30.0),
    commands.boost(interval_ms="1000"), commands.boost().replace("1000,", "01000,"),
    commands.boost().replace(',"ttl_ms":10000', ''),
    commands.boost().replace('"duration_s"', '"ttl_ms"'),
    commands.boost().replace('"action"', '"action":"KEEP","action"'),
])
def test_malformed_commands_do_not_arm_timer(device, payload):
    assert device(payload) is None


def test_audit_rejects_altered_replay_or_timer(tmp_path):
    reply = '{"cmd_id":"c104","run_id":7,"status":"applied","interval_ms":1000,"uptime_ms":63200}'
    cases = commands.TIMELINE[:2]
    lines = [f"COMMAND timeline 7 412 60000 {ms} {payload} {decision} 1000 93200 {reply}"
             for _, ms, payload, decision in cases]
    verify_commands.check("timeline", cases, lines, tmp_path)
    for old, new in [("93200", "95200"), ("replay", "apply"), ("63200", "65200"),
                     ("1000 93200", "5000 93200"), ('"status":', '"status": ')]:
        with pytest.raises(ValueError):
            verify_commands.check("timeline", cases, [lines[0], lines[1].replace(old, new)], tmp_path)
    with pytest.raises(ValueError):
        verify_commands.check("timeline", cases, lines[:1], tmp_path)
