CREATE TABLE IF NOT EXISTS predictions (
    device_id text NOT NULL,
    run_id bigint NOT NULL,
    seq bigint NOT NULL,
    model_version text NOT NULL,
    scores jsonb NOT NULL CHECK (jsonb_array_length(scores)=3),
    prediction smallint NOT NULL CHECK (prediction BETWEEN 0 AND 2),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (device_id,run_id,seq,model_version),
    FOREIGN KEY (device_id,run_id,seq) REFERENCES events
);

CREATE OR REPLACE VIEW diagnostics AS
SELECT c.*, p.model_version, p.prediction, p.scores, p.created_at AS classified_at
FROM cycle_trace c
LEFT JOIN LATERAL (
    SELECT * FROM predictions WHERE device_id=c.device_id AND run_id=c.run_id AND seq=c.seq
    ORDER BY created_at DESC, model_version DESC LIMIT 1
) p ON true;
