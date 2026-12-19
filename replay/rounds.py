"""P2-10 manual experiment. Deliberately repeat each BOOST even after applied."""

from uuid import uuid4

from .commands import boost
from .provision import ROOT
from .tracking import ACK_WAIT_MS

ROUNDS = 10


class RoundTest:
    """Drive consecutive complete cycles on the observer's single event loop."""

    def __init__(self, run, version, publish):
        self.run = run
        self.version = version
        self.publish = publish
        self.online_ms = None
        self.cycle = 0
        self.cmd_id = None
        self.repeat_ms = None
        self.applied = None
        self.replayed = False
        self.restored = False

    def ready(self, now):
        return self.online_ms is not None and now - self.online_ms <= 15000

    def tick(self, now):
        if self.repeat_ms is not None and now >= self.repeat_ms:
            if not self.ready(now) or now - self.repeat_ms >= 8000:
                raise ValueError("stale board or command, retry withheld")
            self.repeat_ms = None
            self.publish(self.payload, 2)

    def receive(self, now, msg, body):
        if body.get("historical") or body.get("run_id", self.run) != self.run:
            return
        if msg.retain or msg.qos != 1:
            raise ValueError("unexpected MQTT delivery")
        if msg.topic == ROOT + "status":
            if (body.get("historical") is not False or body["online"] is not True
                    or body["firmware_version"] != self.version or body["dropped"] != 0):
                raise ValueError("invalid board status, BOOST withheld")
            self.online_ms = now
        elif msg.topic == ROOT + "ack" and body.get("cmd_id") == self.cmd_id and self.cmd_id:
            if body.get("run_id") != self.run:
                raise ValueError("ACK missing run ID")
            if body["status"] == "applied" and body["interval_ms"] == 1000:
                if self.applied is None and self.repeat_ms is not None:
                    self.applied = body
                elif body != self.applied:
                    raise ValueError("missing or changed original applied ACK")
                elif self.repeat_ms is None and not msg.dup:
                    self.replayed = True
            elif body["status"] == "restored" and self.replayed and body["interval_ms"] == 5000:
                self.restored = True
            else:
                raise ValueError(f"unexpected ACK in round {self.cycle}: {body}")
        elif msg.topic == ROOT + "cycle" and body.get("run_id") == self.run:
            cycle = body["cycle_id"]
            if cycle <= self.cycle:
                return
            if (cycle != self.cycle + 1 or not self.ready(now) or (self.cycle and not self.restored)
                    or body.get("historical") is not False or body["complete"] is not True
                    or body["missing_count"] != 0 or body["missing_seconds"]
                    or body["feature_version"] != 1 or len(body["features"]) != 24):
                raise ValueError(f"unsafe or incomplete round at cycle {cycle}, BOOST withheld")
            self.cycle = cycle
            if cycle <= ROUNDS:
                self.cmd_id = f"p210-{uuid4().hex}"
                self.payload = boost(cmd_id=self.cmd_id, run_id=self.run, cycle_id=cycle)
                self.applied = None
                self.replayed = self.restored = False
                self.repeat_ms = now + ACK_WAIT_MS
                self.publish(self.payload, 1)
