"""MQTT v1 ingestion. Keep transport-specific metadata outside the identity."""
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

TOPIC = re.compile(r"edgesense/v1/([a-zA-Z0-9_-]{1,64})/(telemetry|cycle|cmd|ack|status)")
UInt = Annotated[int, Field(ge=0, le=4294967295)]
Positive = Annotated[int, Field(gt=0, le=4294967295)]
Millis = Annotated[int, Field(ge=0, le=2**63 - 1)]


class Message(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")


class Reading(Message):
    seq: Positive
    run_id: Positive
    cycle_id: Positive
    uptime_ms: Millis
    historical: bool = False


class Telemetry(Reading):
    sec: Annotated[int, Field(ge=0, lt=60)]
    interval_ms: Positive
    means: list[FiniteFloat] = Field(min_length=6, max_length=6)


class Cycle(Reading):
    complete: bool
    missing_count: UInt
    missing_seconds: list[Annotated[int, Field(ge=0, lt=60)]]
    features: list[FiniteFloat] | None = Field(default=None, min_length=24, max_length=24)
    feature_version: Positive | None = None

    @model_validator(mode="after")
    def check_cycle(self):
        if (len(set(self.missing_seconds)) != len(self.missing_seconds)
                or len(self.missing_seconds) != self.missing_count
                or self.complete != (self.missing_count == 0)):
            raise ValueError("inconsistent frame count")
        if self.complete:
            if self.features is None or self.feature_version != 1:
                raise ValueError("expected v1 features")
        elif self.features is not None or self.feature_version is not None:
            raise ValueError("incomplete cycle with features")
        return self


class CommandKey(Message):
    cmd_id: str = Field(min_length=1, max_length=128)
    run_id: Positive
    interval_ms: Positive


class Command(CommandKey):
    cycle_id: Positive
    action: Literal["BOOST"]
    duration_s: Positive
    ttl_ms: Positive


class Ack(CommandKey):
    status: Literal["applied", "restored", "rejected"]
    uptime_ms: Millis


class Status(Message):
    online: bool
    historical: bool = False


SCHEMAS = {"telemetry": Telemetry, "cycle": Cycle, "cmd": Command, "ack": Ack, "status": Status}


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row)


def migrate(db):
    with db.transaction():
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            db.execute(path.read_text())


def register(db, device, run, source, expected_ms=5000):
    db.execute("INSERT INTO runs(device_id,run_id,source,expected_ms) VALUES (%s,%s,%s,%s)",
               (device, run, source, expected_ms))


def ingest(db, topic, payload, received_at=None):
    match = TOPIC.fullmatch(topic)
    if not match:
        raise ValueError("unknown v1 topic")
    device, kind = match.groups()
    if isinstance(payload, (str, bytes)):
        payload = json.loads(payload)
    msg = SCHEMAS[kind].model_validate(payload)
    stamp = received_at or datetime.now(UTC)
    data = Jsonb(payload)
    if kind in ("telemetry", "cycle"):
        result = db.execute(
            """INSERT INTO events VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (device, msg.run_id, msg.seq, kind, msg.cycle_id, stamp, data))
    elif kind == "status":
        result = db.execute("INSERT INTO device_status VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                            (device, stamp, data))
    else:
        key = (msg.cmd_id, device, msg.run_id)
        status = "sent" if kind == "cmd" else msg.status
        with db.transaction():
            db.execute("INSERT INTO commands VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", key)
            owner = db.execute("SELECT device_id,run_id FROM commands WHERE cmd_id=%s",
                               (msg.cmd_id,)).fetchone()
            if (owner["device_id"], owner["run_id"]) != key[1:]:
                raise ValueError("command ID already belongs to a different run or device")
            result = db.execute(
                "INSERT INTO command_events VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (*key, status, stamp, data))
    return result.rowcount == 1


if __name__ == "__main__":
    with connect() as db:
        migrate(db)
