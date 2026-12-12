BEGIN;

CREATE OR REPLACE VIEW analytics.powerbi_rms_readings AS
WITH run_bounds AS (
    SELECT
        run_id,
        min(observed_at) + interval '24 hours' AS reference_end,
        max(observed_at) AS documented_endpoint
    FROM analytics.ims_bearing_snapshots
    GROUP BY run_id
),
bearing_reference AS (
    SELECT
        s.run_id,
        s.bearing_id,
        avg(s.max_channel_rms) AS reference_rms
    FROM analytics.ims_bearing_snapshots AS s
    JOIN run_bounds AS b USING (run_id)
    WHERE s.observed_at < b.reference_end
    GROUP BY s.run_id, s.bearing_id
),
scored AS (
    SELECT
        s.run_id,
        s.bearing_id,
        s.observed_at,
        s.max_channel_rms AS observed_rms,
        r.reference_rms,
        s.max_channel_rms / r.reference_rms AS rms_ratio,
        b.documented_endpoint,
        (s.run_id, s.bearing_id) IN ((1, 3), (1, 4), (2, 1), (3, 3))
            AS documented_defect
    FROM analytics.ims_bearing_snapshots AS s
    JOIN run_bounds AS b USING (run_id)
    JOIN bearing_reference AS r USING (run_id, bearing_id)
    WHERE s.observed_at >= b.reference_end
      AND s.observed_at < b.documented_endpoint
      AND r.reference_rms > 0
)
SELECT
    *,
    1.5::double precision AS alert_threshold,
    rms_ratio >= 1.5 AS alert,
    documented_defect
        AND observed_at >= documented_endpoint - interval '24 hours' AS in_target
FROM scored;

CREATE OR REPLACE VIEW analytics.powerbi_rms_episodes AS
WITH previous_reading AS (
    SELECT
        *,
        lag(alert) OVER bearing_timeline AS previous_alert,
        lag(observed_at) OVER bearing_timeline AS previous_observed_at
    FROM analytics.powerbi_rms_readings
    WINDOW bearing_timeline AS (
        PARTITION BY run_id, bearing_id ORDER BY observed_at
    )
),
episode_numbers AS (
    SELECT
        *,
        sum(
            CASE WHEN alert AND (
                previous_alert IS DISTINCT FROM true
                OR observed_at - previous_observed_at > interval '30 minutes'
            ) THEN 1 ELSE 0 END
        ) OVER (
            PARTITION BY run_id, bearing_id ORDER BY observed_at
        ) AS episode_number
    FROM previous_reading
)
SELECT
    run_id,
    bearing_id,
    episode_number,
    min(observed_at) AS started_at,
    max(observed_at) AS last_flag_at,
    count(*) AS flagged_snapshots,
    bool_or(in_target) AS target_episode,
    min(observed_at) FILTER (WHERE in_target) AS first_target_flag_at,
    extract(epoch FROM (
        max(documented_endpoint) - min(observed_at) FILTER (WHERE in_target)
    )) / 3600 AS target_lead_hours
FROM episode_numbers
WHERE alert
GROUP BY run_id, bearing_id, episode_number;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.powerbi_rms_readings) <> 28560
       OR (SELECT count(*) FROM analytics.powerbi_rms_episodes) <> 62
       OR (SELECT count(*) FROM analytics.powerbi_rms_episodes WHERE target_episode) <> 6
       OR (SELECT count(DISTINCT (run_id, bearing_id))
           FROM analytics.powerbi_rms_episodes WHERE target_episode) <> 3 THEN
        RAISE EXCEPTION 'Power BI reporting totals do not match the validated Python replay';
    END IF;
END $$;

COMMIT;

SELECT
    run_id,
    count(*) AS episodes,
    count(*) FILTER (WHERE target_episode) AS target_episodes,
    count(*) FILTER (WHERE NOT target_episode) AS outside_target_episodes,
    count(DISTINCT bearing_id) FILTER (WHERE target_episode) AS defects_warned
FROM analytics.powerbi_rms_episodes
GROUP BY run_id
ORDER BY run_id;
