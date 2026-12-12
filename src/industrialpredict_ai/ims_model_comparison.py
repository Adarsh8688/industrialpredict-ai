"""Compare RMS and logistic warning scores across held-out IMS runs."""

from collections import defaultdict
import csv
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


DEFECTS = {(1, 3), (1, 4), (2, 1), (3, 3)}
RUNS = (1, 2, 3)
DAY = timedelta(hours=24)
RMS_THRESHOLD = 1.5
LOGISTIC_THRESHOLD = 0.5


def prepare_snapshots(source: Path) -> list[dict]:
    groups = defaultdict(list)
    with source.open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            run_id = int(record["run_id"])
            bearing_id = int(record["bearing_id"])
            timestamp = datetime.fromisoformat(record["observed_at"])
            rms = float(record["max_channel_rms"])
            peak = float(record["max_channel_peak"])
            groups[run_id, bearing_id].append((timestamp, rms, peak))

    expected_groups = {(run_id, bearing_id) for run_id in RUNS for bearing_id in range(1, 5)}
    if set(groups) != expected_groups or sum(map(len, groups.values())) != 30_352:
        raise ValueError("Unexpected bearing snapshot inventory")

    prepared = []
    for (run_id, bearing_id), snapshots in sorted(groups.items()):
        snapshots.sort()
        reference_end = snapshots[0][0] + DAY
        endpoint = snapshots[-1][0]
        reference = [(rms, peak) for time, rms, peak in snapshots if time < reference_end]
        reference_rms = mean(rms for rms, _ in reference)
        reference_peak = mean(peak for _, peak in reference)
        if reference_rms <= 0 or reference_peak <= 0:
            raise ValueError(f"Invalid reference for run {run_id}, bearing {bearing_id}")

        for timestamp, rms, peak in snapshots:
            if reference_end <= timestamp < endpoint:
                prepared.append(
                    {
                        "run_id": run_id,
                        "bearing_id": bearing_id,
                        "observed_at": timestamp.isoformat(),
                        "lead_hours": (endpoint - timestamp).total_seconds() / 3600,
                        "target": int(
                            (run_id, bearing_id) in DEFECTS and timestamp >= endpoint - DAY
                        ),
                        "rms_ratio": rms / reference_rms,
                        "peak_ratio": peak / reference_peak,
                    }
                )
    return prepared


def model_inputs(rows: list[dict]) -> list[list[float]]:
    return [[row["rms_ratio"], row["peak_ratio"]] for row in rows]


def compare(source: Path, destination: Path) -> None:
    rows = prepare_snapshots(source)
    scored = []

    for run_id in RUNS:
        train = [row for row in rows if row["run_id"] != run_id]
        test = [row for row in rows if row["run_id"] == run_id]
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(class_weight="balanced", max_iter=1000),
        )
        model.fit(model_inputs(train), [row["target"] for row in train])
        logistic_scores = model.predict_proba(model_inputs(test))[:, 1]
        labels = [row["target"] for row in test]
        target_bearings = {row["bearing_id"] for row in test if row["target"]}

        print(f"\nHeld-out run {run_id} | {len(test):,} scored snapshots")
        for name, scores, threshold in (
            ("RMS", [row["rms_ratio"] for row in test], RMS_THRESHOLD),
            ("Logistic", logistic_scores, LOGISTIC_THRESHOLD),
        ):
            warned = {}
            outside = 0
            for row, score in zip(test, scores, strict=True):
                if score >= threshold:
                    if row["target"]:
                        bearing = row["bearing_id"]
                        warned[bearing] = max(warned.get(bearing, 0), row["lead_hours"])
                    else:
                        outside += 1

            leads = ", ".join(
                f"bearing {bearing}: {hours:.2f} h"
                for bearing, hours in sorted(warned.items())
            ) or "none"
            print(
                f"  {name}: AP={average_precision_score(labels, scores):.3f} | "
                f"defects warned={len(warned)}/{len(target_bearings)} | "
                f"flags outside target={outside} | lead time={leads}"
            )

        for row, score in zip(test, logistic_scores, strict=True):
            scored.append({**row, "logistic_score": float(score)})

    keys = {(row["run_id"], row["bearing_id"], row["observed_at"]) for row in scored}
    if len(scored) != 28_560 or len(keys) != len(scored):
        raise ValueError(f"Unexpected comparison output: {len(scored)} rows, {len(keys)} keys")

    temporary = destination.with_suffix(".csv.partial")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(scored[0]))
        writer.writeheader()
        writer.writerows(scored)
    temporary.replace(destination)
    print(f"\nComparison validated: {len(scored):,} unique held-out scores.")


if __name__ == "__main__":
    compare(
        Path("data/processed/ims_bearing_snapshots.csv"),
        Path("data/processed/ims_held_out_scores.csv"),
    )
