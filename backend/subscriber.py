"""A receive-only MQTT client. Acknowledge valid input after SQL commit."""
import csv
import logging
import os
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import Event

import paho.mqtt.client as mqtt

from .store import connect, ingest

ready = Event()


def subscribe(client, userdata, flags, reason, properties):
    if not reason.is_failure:
        client.subscribe([("edgesense/v1/+/" + kind, 1)
                          for kind in ("telemetry", "cycle", "ack", "status")])


def subscribed(client, userdata, mid, reasons, properties):
    if len(reasons) == 4 and all(code.value == 1 for code in reasons):
        ready.set()


@contextmanager
def listen():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="edgesense-observer",
                         clean_session=False, manual_ack=True)
    client.username_pw_set("observer", os.environ["MQ_PASSWORD"])
    client.on_connect = subscribe
    client.on_subscribe = subscribed
    client.on_disconnect = lambda *args: ready.clear()
    with connect() as db, open("/evidence/receipts.csv", "a", buffering=1) as file:
        receipts = csv.writer(file)

        def receive(client, userdata, msg):
            start = time.monotonic_ns()
            stamp = datetime.now(UTC)
            try:
                inserted = ingest(db, msg.topic, msg.payload, stamp)
            except ValueError as exc:
                logging.warning("Rejected %s: %s", msg.topic, exc)
            except Exception:
                ready.clear()
                logging.exception("Ingestion stopped before PUBACK")
                client.disconnect()
                return
            else:
                end = time.monotonic_ns()
                if msg.topic.endswith("/telemetry"):
                    import json
                    payload = json.loads(msg.payload)
                    receipts.writerow((msg.topic.split("/")[2], payload["run_id"], payload["seq"],
                                       start, end, int(inserted)))
            client.ack(msg.mid, msg.qos)

        client.on_message = receive
        client.connect("mq", 1883)
        client.loop_start()
        try:
            if not ready.wait(15):
                raise RuntimeError("MQTT subscription failed")
            yield
        finally:
            client.disconnect()
            client.loop_stop()
            ready.clear()
