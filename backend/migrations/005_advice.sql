-- Suggestions are append-only. A simulated authorization is never a sent command.
CREATE TABLE IF NOT EXISTS advice (
    advice_id uuid PRIMARY KEY,
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    seq bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    record jsonb NOT NULL,
    FOREIGN KEY (device_id,run_id,seq) REFERENCES events
);
CREATE INDEX IF NOT EXISTS advice_by_cycle ON advice(device_id,run_id,seq);
