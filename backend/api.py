"""Read-only v1 endpoints for MQTT history."""
import os
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .responses import Decision, Diagnostic, Event, Latest
from .store import connect
from .subscriber import listen, ready


@asynccontextmanager
async def lifespan(app):
    with listen() if os.getenv("MQ_PASSWORD") else nullcontext():
        yield


app = FastAPI(title="EdgeSense", version="1.0", lifespan=lifespan)


def require(row):
    if row is None:
        raise HTTPException(404, "No matching record")
    return row


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    if os.getenv("MQ_PASSWORD") and not ready.is_set():
        raise HTTPException(503, "MQTT disconnected")
    with connect() as db:
        db.execute("SELECT 1 FROM events LIMIT 1")
    return {"ready": True}


@app.get("/v1/devices/{device_id}/latest")
def latest(device_id: str) -> Latest:
    with connect() as db:
        result = require(db.execute("SELECT * FROM latest WHERE device_id=%s", (device_id,)).fetchone())
        result["gaps"] = db.execute("""SELECT first_seq,last_seq FROM gaps
            WHERE device_id=%s AND run_id=%s ORDER BY first_seq""",
            (device_id, result["run_id"])).fetchall()
        return result


@app.get("/v1/devices/{device_id}/runs/{run_id}/cycles/{cycle_id}")
def cycle(device_id: str, run_id: int, cycle_id: int) -> Diagnostic:
    """Trace the last telemetry before cycle end, classification and recent alerts."""
    with connect() as db:
        return require(db.execute("""SELECT c.*, recent.* FROM diagnostics c
            CROSS JOIN LATERAL (
                SELECT count(*) AS recent_complete,
                       CASE WHEN count(*)=count(prediction) AND count(*)>0
                            THEN count(*) FILTER (WHERE prediction>0) END AS recent_alerts
                FROM (SELECT prediction FROM diagnostics d
                      WHERE d.device_id=c.device_id AND d.run_id=c.run_id AND d.seq<=c.seq
                        AND d.skip_reason IS NULL ORDER BY d.seq DESC LIMIT 3) history
            ) recent
            WHERE device_id=%s AND run_id=%s AND cycle_id=%s ORDER BY seq DESC LIMIT 1""",
            (device_id, run_id, cycle_id)).fetchone())


@app.get("/v1/devices/{device_id}/runs/{run_id}/events/{seq}")
def event(device_id: str, run_id: int, seq: int) -> Event:
    with connect() as db:
        return require(db.execute("""SELECT e.*,coalesce(r.source,'unknown') AS source
            FROM events e LEFT JOIN runs r USING(device_id,run_id)
            WHERE device_id=%s AND run_id=%s AND seq=%s""", (device_id, run_id, seq)).fetchone())


@app.get("/v1/decisions/{cmd_id}")
def decision(cmd_id: str, device_id: str | None = None) -> Decision:
    """Phase 3 contains manual commands only. No policy or model suggested them."""
    with connect() as db:
        owner = require(db.execute("""SELECT c.*,coalesce(r.source,'unknown') AS source
            FROM commands c LEFT JOIN runs r USING(device_id,run_id)
            WHERE cmd_id=%s""", (cmd_id,)).fetchone())
        if device_id is not None and device_id != owner["device_id"]:
            raise HTTPException(404, "No matching record")
        rows = db.execute("""SELECT status,received_at,payload FROM command_events
            WHERE cmd_id=%s ORDER BY received_at""", (cmd_id,)).fetchall()
        return dict(**owner, command=next((r for r in rows if r["status"] == "sent"), None),
                    acks=[r for r in rows if r["status"] != "sent"],
                    model_version=None, scores=None, policy=None)


@app.get("/v1/devices/{device_id}/runs/{run_id}/cycles/{cycle_id}/advice")
def advice(device_id: str, run_id: int, cycle_id: int) -> list[dict]:
    """Read offline suggestions and manual review reasons separately from sent commands."""
    with connect() as db:
        return db.execute("""SELECT a.advice_id, a.created_at, a.seq, a.record
            FROM advice a JOIN events e USING(device_id,run_id,seq)
            WHERE e.device_id=%s AND e.run_id=%s AND e.cycle_id=%s
            ORDER BY a.created_at, a.advice_id""", (device_id, run_id, cycle_id)).fetchall()
