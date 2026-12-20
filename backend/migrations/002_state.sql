-- Registration order defines recency across reboots. A delayed read cannot
-- activate an unregistered run. A newer run may have no telemetry yet.
CREATE OR REPLACE VIEW latest AS
WITH active AS (
    SELECT DISTINCT ON (r.device_id) r.*, e.seq AS last_seq
    FROM runs r
    JOIN LATERAL (
        SELECT seq FROM events
        WHERE device_id=r.device_id AND run_id=r.run_id
          AND NOT coalesce((payload->>'historical')::boolean,false)
        ORDER BY seq DESC LIMIT 1
    ) e ON true
    ORDER BY r.device_id, r.ordinal DESC
)
SELECT a.device_id, a.run_id, a.source, a.last_seq, t.seq, t.cycle_id,
       t.received_at, (t.payload->>'uptime_ms')::bigint AS uptime_ms,
       (t.payload->>'interval_ms')::bigint AS interval_ms,
       coalesce(ack.interval_ms, a.expected_ms) AS expected_ms
FROM active a
LEFT JOIN LATERAL (
    SELECT * FROM events
    WHERE device_id=a.device_id AND run_id=a.run_id AND kind='telemetry'
      AND NOT coalesce((payload->>'historical')::boolean,false)
    ORDER BY seq DESC LIMIT 1
) t ON true
LEFT JOIN LATERAL (
    SELECT (payload->>'interval_ms')::integer AS interval_ms FROM command_events
    WHERE device_id=a.device_id AND run_id=a.run_id AND status IN ('applied','restored')
      AND (payload->>'uptime_ms')::bigint <= (t.payload->>'uptime_ms')::bigint
    ORDER BY (payload->>'uptime_ms')::bigint DESC LIMIT 1
) ack ON true;

-- Represent ranges rather than expanding an untrusted sequence gap into rows.
-- On v1 hardware, status and ACK occupy queue slots too, so these are candidate
-- holes between observed run events, not a count of lost telemetry.
CREATE OR REPLACE VIEW gaps AS
WITH spans AS (
    SELECT e.device_id, e.run_id, r.source, e.seq,
           lag(e.seq,1,CASE WHEN source='simulation' THEN 0 ELSE NULL END::bigint)
             OVER (PARTITION BY e.device_id,e.run_id ORDER BY seq) AS prev
    FROM events e LEFT JOIN runs r USING(device_id,run_id)
)
SELECT device_id,run_id,prev+1 AS first_seq,seq-1 AS last_seq,source
FROM spans WHERE seq>prev+1;
