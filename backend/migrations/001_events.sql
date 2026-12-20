-- A run's origin is assigned by the operator, never by the MQTT payload.
CREATE TABLE IF NOT EXISTS runs (
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    ordinal bigint GENERATED ALWAYS AS IDENTITY,
    source text NOT NULL CHECK (source IN ('board', 'simulation', 'injection')),
    expected_ms integer NOT NULL CHECK (expected_ms > 0),
    PRIMARY KEY (device_id, run_id)
);

CREATE TABLE IF NOT EXISTS events (
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    seq bigint NOT NULL CHECK (seq > 0),
    kind text NOT NULL CHECK (kind IN ('telemetry','cycle')),
    cycle_id bigint NOT NULL,
    received_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (device_id, run_id, seq)
);
CREATE INDEX IF NOT EXISTS events_by_cycle ON events (device_id, run_id, cycle_id, kind, seq);

-- Firmware v1 status has no run_id. Keep its original envelope separately.
CREATE TABLE IF NOT EXISTS device_status (
    device_id text NOT NULL,
    received_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (device_id, received_at)
);

-- An ACK may arrive before the corresponding command log is imported.
CREATE TABLE IF NOT EXISTS commands (
    cmd_id text PRIMARY KEY,
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    UNIQUE (cmd_id, device_id, run_id)
);
CREATE TABLE IF NOT EXISTS command_events (
    cmd_id text NOT NULL,
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    status text NOT NULL CHECK (status IN ('sent','applied','restored','rejected')),
    received_at timestamptz NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (cmd_id, status),
    FOREIGN KEY (cmd_id, device_id, run_id) REFERENCES commands (cmd_id, device_id, run_id)
);
