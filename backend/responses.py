"""Public OpenAPI response schemas. Payloads remain the original v1 messages."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Source = Literal["board", "simulation", "injection", "unknown"]


class Gap(BaseModel):
    first_seq: int
    last_seq: int


class Latest(BaseModel):
    device_id: str
    run_id: int
    source: Source
    last_seq: int = Field(description="Newest live cycle or telemetry sequence")
    seq: int | None = Field(description="Newest live telemetry sequence, if present")
    cycle_id: int | None
    received_at: datetime | None
    uptime_ms: int | None
    interval_ms: int | None
    expected_ms: int
    gaps: list[Gap] = Field(description="Candidate gaps. Firmware v1 shares the queue with status and ACK.")


class Record(BaseModel):
    device_id: str
    run_id: int
    source: Source
    seq: int
    cycle_id: int
    received_at: datetime
    payload: dict


class Event(Record):
    kind: Literal["telemetry", "cycle"]


class Diagnostic(Record):
    telemetry_seq: int | None
    actual_ms: int | None
    expected_ms: int | None
    skip_reason: str | None
    model_version: str | None
    prediction: Literal[0, 1, 2] | None
    scores: tuple[float, float, float] | None = Field(description="No leakage, slight, severe")
    classified_at: datetime | None
    recent_complete: int
    recent_alerts: int | None = Field(description="Nonzero predictions among up to three complete "
                                                "cycles including this one. Null until all are scored.")


class CommandEvent(BaseModel):
    status: Literal["sent", "applied", "restored", "rejected"]
    received_at: datetime
    payload: dict


class Decision(BaseModel):
    device_id: str
    run_id: int
    source: Source
    cmd_id: str
    command: CommandEvent | None
    acks: list[CommandEvent]
    model_version: None
    scores: None
    policy: None
