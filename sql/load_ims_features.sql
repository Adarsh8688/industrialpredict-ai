BEGIN;

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.ims_channel_features (
    run_id smallint NOT NULL CHECK (run_id BETWEEN 1 AND 3),
    observed_at timestamp without time zone NOT NULL,
    bearing_id smallint NOT NULL CHECK (bearing_id BETWEEN 1 AND 4),
    channel smallint NOT NULL,
    sample_count integer NOT NULL CHECK (sample_count = 20480),
    rms double precision NOT NULL CHECK (rms >= 0),
    std_dev double precision NOT NULL CHECK (std_dev >= 0),
    absolute_peak double precision NOT NULL CHECK (absolute_peak >= 0),
    crest_factor double precision CHECK (crest_factor >= 1),
    PRIMARY KEY (run_id, observed_at, channel),
    CHECK (
        (run_id = 1 AND channel BETWEEN 1 AND 8
                    AND bearing_id = (channel + 1) / 2)
        OR
        (run_id IN (2, 3) AND channel BETWEEN 1 AND 4
                          AND bearing_id = channel)
    )
);

CREATE TEMP TABLE ims_feature_stage
    (LIKE analytics.ims_channel_features INCLUDING ALL)
    ON COMMIT DROP;

\copy ims_feature_stage FROM '/tmp/ims_channel_features.csv' WITH (FORMAT csv, HEADER true)

DO $$
BEGIN
    IF (SELECT count(*) FROM ims_feature_stage WHERE run_id = 1) <> 17248
       OR (SELECT count(*) FROM ims_feature_stage WHERE run_id = 2) <> 3936
       OR (SELECT count(*) FROM ims_feature_stage WHERE run_id = 3) <> 17792 THEN
        RAISE EXCEPTION 'Staged feature counts differ from the validated CSV';
    END IF;
END $$;

INSERT INTO analytics.ims_channel_features
    (run_id, observed_at, bearing_id, channel, sample_count,
     rms, std_dev, absolute_peak, crest_factor)
SELECT run_id, observed_at, bearing_id, channel, sample_count,
       rms, std_dev, absolute_peak, crest_factor
FROM ims_feature_stage
ON CONFLICT (run_id, observed_at, channel) DO UPDATE SET
    bearing_id = EXCLUDED.bearing_id,
    sample_count = EXCLUDED.sample_count,
    rms = EXCLUDED.rms,
    std_dev = EXCLUDED.std_dev,
    absolute_peak = EXCLUDED.absolute_peak,
    crest_factor = EXCLUDED.crest_factor;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.ims_channel_features) <> 38976 THEN
        RAISE EXCEPTION 'PostgreSQL feature table does not contain 38,976 rows';
    END IF;
END $$;

COMMIT;

SELECT run_id,
       count(DISTINCT observed_at) AS snapshots,
       count(*) AS feature_rows
FROM analytics.ims_channel_features
GROUP BY run_id
ORDER BY run_id;
