CREATE OR REPLACE VIEW intervals AS
SELECT e.device_id, e.run_id, e.cycle_id, e.seq, e.received_at, e.payload,
       coalesce(r.source,'unknown') AS source,
       (e.payload->>'interval_ms')::bigint AS actual_ms,
       coalesce(ack.interval_ms, r.expected_ms) AS expected_ms
FROM events e LEFT JOIN runs r USING(device_id,run_id)
LEFT JOIN LATERAL (
    SELECT (payload->>'interval_ms')::integer AS interval_ms FROM command_events
    WHERE device_id=e.device_id AND run_id=e.run_id AND status IN ('applied','restored')
      AND (payload->>'uptime_ms')::bigint <= (e.payload->>'uptime_ms')::bigint
    ORDER BY (payload->>'uptime_ms')::bigint DESC LIMIT 1
) ack ON true
WHERE e.kind='telemetry';

CREATE OR REPLACE VIEW cycle_trace AS
SELECT c.device_id,c.run_id,c.cycle_id,c.seq,c.received_at,c.payload,
       coalesce(r.source,'unknown') AS source,
       t.seq AS telemetry_seq, t.actual_ms, t.expected_ms,
       CASE WHEN NOT (c.payload->>'complete')::boolean THEN 'missing_frames'
            WHEN (c.payload->>'historical')::boolean THEN 'historical'
            WHEN r.source IS NULL THEN 'unknown_run' END AS skip_reason
FROM events c LEFT JOIN runs r USING(device_id,run_id)
LEFT JOIN LATERAL (
    SELECT * FROM intervals WHERE device_id=c.device_id AND run_id=c.run_id
      AND cycle_id=c.cycle_id AND seq<c.seq ORDER BY seq DESC LIMIT 1
) t ON true
WHERE c.kind='cycle';
