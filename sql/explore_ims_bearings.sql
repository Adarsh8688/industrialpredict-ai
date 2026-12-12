BEGIN;

CREATE OR REPLACE VIEW analytics.ims_bearing_snapshots AS
SELECT
    run_id,
    observed_at,
    bearing_id,
    count(*) AS channel_count,
    max(rms) AS max_channel_rms,
    max(absolute_peak) AS max_channel_peak
FROM analytics.ims_channel_features
GROUP BY run_id, observed_at, bearing_id;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.ims_bearing_snapshots WHERE run_id = 1) <> 8624
       OR (SELECT count(*) FROM analytics.ims_bearing_snapshots WHERE run_id = 2) <> 3936
       OR (SELECT count(*) FROM analytics.ims_bearing_snapshots WHERE run_id = 3) <> 17792 THEN
        RAISE EXCEPTION 'Unexpected bearing snapshot counts';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.ims_bearing_snapshots
        WHERE channel_count <> CASE WHEN run_id = 1 THEN 2 ELSE 1 END
    ) THEN
        RAISE EXCEPTION 'Unexpected number of channels per bearing snapshot';
    END IF;
END $$;

COMMIT;

SELECT
    run_id,
    count(*) AS bearing_snapshots,
    count(DISTINCT bearing_id) AS bearings,
    min(channel_count) AS channels_per_bearing
FROM analytics.ims_bearing_snapshots
GROUP BY run_id
ORDER BY run_id;

WITH run_bounds AS (
    SELECT
        run_id,
        min(observed_at) AS first_snapshot,
        max(observed_at) AS last_snapshot
    FROM analytics.ims_bearing_snapshots
    GROUP BY run_id
),
window_summary AS (
    SELECT
        s.run_id,
        s.bearing_id,
        count(*) FILTER (
            WHERE s.observed_at < b.first_snapshot + interval '24 hours'
        ) AS early_count,
        count(*) FILTER (
            WHERE s.observed_at > b.last_snapshot - interval '24 hours'
        ) AS late_count,
        avg(s.max_channel_rms) FILTER (
            WHERE s.observed_at < b.first_snapshot + interval '24 hours'
        ) AS early_mean_rms,
        avg(s.max_channel_rms) FILTER (
            WHERE s.observed_at > b.last_snapshot - interval '24 hours'
        ) AS late_mean_rms
    FROM analytics.ims_bearing_snapshots AS s
    JOIN run_bounds AS b USING (run_id)
    GROUP BY s.run_id, s.bearing_id
)
SELECT
    run_id,
    bearing_id,
    early_count,
    late_count,
    round(early_mean_rms::numeric, 4) AS early_mean_rms,
    round(late_mean_rms::numeric, 4) AS late_mean_rms,
    round((late_mean_rms / nullif(early_mean_rms, 0))::numeric, 2) AS late_to_early_ratio
FROM window_summary
ORDER BY run_id, bearing_id;
