"""Track one BOOST on a single event loop, using host monotonic milliseconds."""

import json
from uuid import uuid4

from .commands import boost
from .provision import ROOT

ACK_WAIT_MS = 2000
ACK_INTERVALS = {"applied": (1000,), "rejected": (1000, 5000), "restored": (5000,)}


class BoostTracker:
    """Only poll() publishes. Keep the tracker after timeout to reconcile late ACKs."""

    def __init__(self, run_id, cycle_id, *, cmd_id=None):
        self.cmd_id = cmd_id if cmd_id is not None else uuid4().hex
        self.run_id = run_id
        self.cycle_id = cycle_id
        self._payload = boost(cmd_id=self.cmd_id, run_id=run_id, cycle_id=cycle_id)
        self.status = "pending"
        self.deadline_ms = None
        self._sent = set()
        self.pubacks = set()
        self.acks = {}
        self.events = []

    @property
    def retries(self):
        return max(0, len(self._sent) - 1)

    def _record(self, now_ms, event, **fields):
        self.events.append(dict(host_ms=now_ms, event=event, status=self.status, **fields))

    def _expire(self, now_ms):
        # A reply can arrive before the next timer poll. Preserve the timeout
        # at its actual deadline even in that case.
        if self.deadline_ms is not None and self.retries and now_ms >= self.deadline_ms:
            self.status = "unconfirmed"
            self._record(self.deadline_ms, "timeout")
            self.deadline_ms = None

    def poll(self, now_ms, publish):
        """Call on start and at each deadline. publish is a QoS 1 client.publish."""
        self._expire(now_ms)
        if self.status != "pending" or (self.deadline_ms is not None and now_ms < self.deadline_ms):
            return
        sent = publish(ROOT + "cmd", self._payload, qos=1, retain=False)
        if sent.rc or sent.mid in self._sent:
            raise RuntimeError(f"invalid MQTT publish result: rc={sent.rc}, mid={sent.mid}")
        self._sent.add(sent.mid)
        self.deadline_ms = now_ms + ACK_WAIT_MS
        self._record(now_ms, "retry" if self.retries else "send", mid=sent.mid,
                     payload=self._payload)

    def puback(self, now_ms, mid):
        """Broker receipt never confirms execution or moves the deadline."""
        self._expire(now_ms)
        if mid in self._sent and mid not in self.pubacks:
            self.pubacks.add(mid)
            self._record(now_ms, "puback", mid=mid)

    def ack(self, now_ms, topic, payload, *, qos, retain):
        """Record each device status once, independently of the transport ACKs."""
        self._expire(now_ms)
        if not self._sent or topic != ROOT + "ack" or qos != 1 or retain:
            return
        try:
            if isinstance(payload, bytes):
                payload = payload.decode()
            body = json.loads(payload)
        except (TypeError, ValueError):
            return
        if (not isinstance(body, dict) or body.get("cmd_id") != self.cmd_id
                or type(body.get("run_id")) is not int or body["run_id"] != self.run_id
                or type(body.get("uptime_ms")) is not int or body["uptime_ms"] < 0
                or type(body.get("interval_ms")) is not int):
            return
        status = body.get("status")
        if not isinstance(status, str) or body["interval_ms"] not in ACK_INTERVALS.get(status, ()):
            return
        if status in self.acks:
            if self.acks[status] != body:
                raise ValueError(f"conflicting {status} ACK for {self.cmd_id}")
            return
        self.acks[status] = body
        # restored is a separate event, never a substitute for applied.
        if self.status == "pending" and status in ("applied", "rejected"):
            self.status = status
            self.deadline_ms = None
        self._record(now_ms, "ack", payload=payload, late=self.status == "unconfirmed")
