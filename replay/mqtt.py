"""Collect P2-05 Broker evidence inside the temporary Docker network."""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import paho.mqtt.client as mqtt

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


def capture(dest, password):
    client, _ = connect("observer", password)
    if subscribe(client, ROOT + "+").value != 1:
        raise ValueError("observer subscription failed")
    cycles = set()
    with (dest / "messages.jsonl").open("x") as stream:
        def receive(c, u, msg):
            body = json.loads(msg.payload)
            record(stream, topic=msg.topic, qos=msg.qos, retain=msg.retain, payload=body)
            if not body.get("historical"):
                print(msg.topic, body.get("run_id"), body.get("cycle_id"), body["uptime_ms"])
                if msg.topic == ROOT + "cycle":
                    cycles.add((body["run_id"], body["cycle_id"]))

        client.on_message = receive
        print("Observer ready")
        wait(client, lambda: any((run, 1) in cycles and (run, 2) in cycles
                                 for run, _ in cycles), 300)
    client.disconnect()


def loopback(board, observer, dest):
    """Exercise allowed MQTT 3.1.1 delivery without sending synthetic data to a board."""
    reader, _ = connect("observer", observer)
    if subscribe(reader, ROOT + "+").value != 1:
        raise ValueError("observer subscription failed")
    received = []
    reader.on_message = lambda c, u, msg: received.append((msg.topic, msg.payload, msg.qos))
    writer, _ = connect(DEVICE, board)
    with (dest / "loopback.jsonl").open("x") as stream:
        for kind in ("telemetry", "cycle", "status"):
            topic = ROOT + kind
            payload = b'{"probe":true}'
            sent = writer.publish(topic, payload, qos=1)
            wait(writer, sent.is_published)
            wait(reader, lambda: received)
            if received.pop() != (topic, payload, 1):
                raise ValueError("unexpected loopback")
            record(stream, topic=topic, qos=1, probe=True)
    reader.disconnect()
    writer.disconnect()


def main(mode, dest):
    board, observer = (dest.parent / "passwords").read_text().splitlines()
    with (dest / "access.jsonl").open("x") as stream:
        probe(board, stream)
    if mode == "mqtt-board":
        capture(dest, observer)
    else:
        loopback(board, observer, dest)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
