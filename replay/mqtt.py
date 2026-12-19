"""Collect P2-05 and P2-08 evidence inside the temporary Docker network."""

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt

from .commands import boost
from .provision import DEVICE, ROOT


def record(stream, **fields):
    row = dict(received_at=datetime.now(UTC).isoformat(), **fields)
    print(json.dumps(row), file=stream, flush=True)


def wait(client, done, seconds=5):
    end = time.monotonic() + seconds
    while not done():
        rc = client.loop(timeout=0.2)
        if not done() and (rc or time.monotonic() >= end):
            raise RuntimeError(f"MQTT response missing, rc={rc}")


def connect(user=None, password=None, protocol=mqtt.MQTTv311):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=protocol)
    if user:
        client.username_pw_set(user, password)
    results = []
    client.on_connect = lambda c, u, flags, reason, props: results.append(reason)
    for attempt in range(20):
        try:
            client.connect("mq", 1883)
            break
        except OSError:
            if attempt == 19:
                raise
            time.sleep(0.25)
    wait(client, lambda: results)
    if user and results[0].is_failure:
        raise RuntimeError(str(results[0]))
    return client, results[0]


def subscribe(client, topic):
    results = []
    client.on_subscribe = lambda c, u, mid, codes, props: results.extend(codes)
    client.subscribe(topic, qos=1)
    wait(client, lambda: results)
    return results[0]


def probe(password, stream):
    def check(action, code, expected):
        record(stream, action=action, code=code.value, reason=str(code))
        print(action, code, flush=True)
        if code.value != expected:
            raise ValueError(f"unexpected {action} response: {code}")

    client, result = connect()
    check("anonymous", result, 135)
    client.disconnect()
    client, _ = connect(DEVICE, password)
    check("own cmd SUBACK", subscribe(client, ROOT + "cmd"), 1)
    check("foreign cmd SUBACK", subscribe(client, "edgesense/v1/other/cmd"), 128)
    check("wildcard SUBACK", subscribe(client, "edgesense/v1/#"), 128)
    sent = client.publish("edgesense/v1/other/telemetry", b"{}", qos=1)
    wait(client, sent.is_published)
    client.disconnect()

    # MQTT 3.1.1 PUBACK has no reason code. Probe the same ACL with MQTT 5.
    client, _ = connect(DEVICE, password, mqtt.MQTTv5)
    results = []
    client.on_publish = lambda c, u, mid, code, props: results.append(code)
    client.publish("edgesense/v1/other/telemetry", b"{}", qos=1)
    wait(client, lambda: results)
    check("foreign PUBACK (MQTT 5)", results[0], 135)
    client.disconnect()


def send_boost(dest, password, run):
    """One explicit lab command. The sender exits before the device restores."""
    cmd_id = f"p208-{uuid4().hex}"
    body = boost(cmd_id=cmd_id, run_id=run, cycle_id=1)
    client, _ = connect("controller", password)
    with (dest / "command.json").open("x") as stream:
        json.dump(dict(sent_at=datetime.now(UTC).isoformat(), source="manual_test",
                       topic=ROOT + "cmd", qos=1, retain=False, payload=json.loads(body)), stream)
    sent = client.publish(ROOT + "cmd", body, qos=1, retain=False)
    wait(client, sent.is_published)
    client.disconnect()
    print("Test command sent, controller disconnected", body)
    return cmd_id


def capture(dest, password, controller=None, run=None):
    client, _ = connect("observer", password)
    if subscribe(client, ROOT + "+").value != 1:
        raise ValueError("observer subscription failed")
    cycles = set()
    cmd_id, replies = None, set()
    version = (dest.parent / "version.txt").read_text().strip()
    ready = False
    with (dest / "messages.jsonl").open("x") as stream:
        def receive(c, u, msg):
            nonlocal ready, cmd_id
            body = json.loads(msg.payload)
            record(stream, topic=msg.topic, qos=msg.qos, retain=msg.retain, payload=body)
            if body.get("historical"):
                return
            print(msg.topic, body.get("run_id"), body.get("cycle_id"), body["uptime_ms"],
                  body.get("status", body.get("interval_ms", "")))
            if msg.topic == ROOT + "status":
                ready = (body["online"] is True and body["firmware_version"] == version
                         and body["dropped"] == 0)
            if (msg.topic == ROOT + "ack" and cmd_id and body["cmd_id"] == cmd_id
                    and body["run_id"] == run):
                replies.add(body["status"])
            if msg.topic != ROOT + "cycle" or (run is not None and body["run_id"] != run):
                return
            key = (body["run_id"], body["cycle_id"])
            if run is not None and key == (run, 1) and key not in cycles:
                if (not ready or body.get("historical") is not False or msg.retain or msg.qos != 1
                        or body["complete"] is not True or body["missing_count"] != 0
                        or body["missing_seconds"] or len(body["features"]) != 24):
                    raise ValueError("unsafe or incomplete cycle, BOOST withheld")
                cmd_id = send_boost(dest, controller, run)
            cycles.add(key)

        client.on_message = receive
        print("Observer ready")
        wait(client, lambda: any((r, 1) in cycles and (r, 2) in cycles for r, _ in cycles), 300)
    client.disconnect()
    if run is not None and replies != {"applied", "restored"}:
        raise ValueError(f"expected applied and restored for {cmd_id}, received {replies}")


def loopback(board, observer, controller, dest):
    """Exercise allowed MQTT 3.1.1 delivery without sending synthetic data to a board."""
    reader, _ = connect("observer", observer)
    if subscribe(reader, ROOT + "+").value != 1:
        raise ValueError("observer subscription failed")
    received = []
    reader.on_message = lambda c, u, msg: received.append((msg.topic, msg.payload, msg.qos))
    writer, _ = connect(DEVICE, board)
    with (dest / "loopback.jsonl").open("x") as stream:
        payload = b'{"probe":true}'
        for kind in ("telemetry", "cycle", "status", "ack"):
            topic = ROOT + kind
            sent = writer.publish(topic, payload, qos=1)
            wait(writer, sent.is_published)
            wait(reader, lambda: received)
            if received.pop() != (topic, payload, 1):
                raise ValueError("unexpected loopback")
            record(stream, topic=topic, qos=1, probe=True)
        if controller:
            check_commands(writer, board, observer, controller, stream)
    reader.disconnect()
    writer.disconnect()


def check_commands(writer, board, observer, controller, stream):
    payload = b'{"probe":true}'
    received = []
    sender, _ = connect("controller", controller)
    if subscribe(writer, ROOT + "cmd").value != 1:
        raise ValueError("board subscription failed")
    writer.on_message = lambda c, u, msg: received.append((msg.topic, msg.payload, msg.qos))
    sent = sender.publish(ROOT + "cmd", payload, qos=1)
    wait(sender, sent.is_published)
    wait(writer, lambda: received)
    if received.pop() != (ROOT + "cmd", payload, 1):
        raise ValueError("unexpected command loopback")
    record(stream, topic=ROOT + "cmd", qos=1, probe=True)
    sender.disconnect()
    for user, password, topic in [(DEVICE, board, ROOT + "cmd"),
                                  ("observer", observer, ROOT + "cmd"),
                                  ("controller", controller, ROOT + "ack"),
                                  ("controller", controller, "edgesense/v1/other/cmd")]:
        client, _ = connect(user, password, mqtt.MQTTv5)
        results = []
        client.on_publish = lambda c, u, mid, code, props: results.append(code.value)
        client.publish(topic, payload, qos=1)
        wait(client, lambda: results)
        if results != [135]:
            raise ValueError(f"unexpected publish permission: {user} {topic}")
        record(stream, user=user, topic=topic, denied=results[0])
        client.disconnect()


def main(mode, dest):
    board, observer, *extra = (dest.parent / "passwords").read_text().splitlines()
    controller = extra[0] if extra else None
    with (dest / "access.jsonl").open("x") as stream:
        probe(board, stream)
    if mode == "mqtt-boost":
        if not controller:
            raise ValueError("missing controller credentials")
        run = int(os.environ["RUN_ID"])
        if not 3 <= run <= 0xffffffff:
            raise ValueError("choose a fresh u32 run ID >= 3")
        capture(dest, observer, controller, run)
    elif mode == "mqtt-board":
        capture(dest, observer)
    else:
        loopback(board, observer, controller, dest)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
