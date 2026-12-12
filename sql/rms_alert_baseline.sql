WITH documented_defects (run_id, bearing_id) AS (
    VALUES (1, 3), (1, 4), (2, 1), (3, 3)
),
run_bounds AS (
    SELECT
        run_id,
        min(observed_at) AS first_snapshot,
        max(observed_at) AS endpoint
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
    WHERE s.observed_at < b.first_snapshot + interval '24 hours'
    GROUP BY s.run_id, s.bearing_id
),
scored AS (
    SELECT
        s.run_id,
        s.bearing_id,
        s.observed_at,
        b.endpoint,
        d.bearing_id IS NOT NULL AS documented_defect,
        s.observed_at >= b.endpoint - interval '24 hours' AS in_final_day,
        s.max_channel_rms >= 1.5 * r.reference_rms AS alert
    FROM analytics.ims_bearing_snapshots AS s
    JOIN run_bounds AS b USING (run_id)
    JOIN bearing_reference AS r USING (run_id, bearing_id)
    LEFT JOIN documented_defects AS d USING (run_id, bearing_id)
    WHERE s.observed_at >= b.first_snapshot + interval '24 hours'
      AND s.observed_at < b.endpoint
      AND r.reference_rms > 0
),
bearing_results AS (
    SELECT
        run_id,
        bearing_id,
        documented_defect,
        count(*) AS scored_snapshots,
        count(*) FILTER (WHERE alert AND in_final_day) AS final_day_flags,
        count(*) FILTER (
            WHERE alert AND (NOT documented_defect OR NOT in_final_day)
        ) AS flags_outside_target,
        max(endpoint) - min(observed_at) FILTER (
            WHERE documented_defect AND alert AND in_final_day
        ) AS lead_time
    FROM scored
    GROUP BY run_id, bearing_id, documented_defect
)
SELECT
    run_id,
    bearing_id,
    documented_defect,
    scored_snapshots,
    final_day_flags,
    flags_outside_target,
    round((extract(epoch FROM lead_time) / 3600)::numeric, 2) AS lead_hours,
    count(*) FILTER (WHERE lead_time IS NOT NULL) OVER () AS defects_warned,
    count(*) FILTER (WHERE documented_defect) OVER () AS documented_defects
FROM bearing_results
ORDER BY run_id, bearing_id;
