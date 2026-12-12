"""Group flagged IMS snapshots into maintenance alert episodes."""

from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
from pathlib import Path


METHODS = (
    ("rms", "rms_ratio", 1.5),
    ("logistic", "logistic_score", 0.5),
)
MAX_GAP = timedelta(minutes=30)
EXPECTED_OUTSIDE_FLAGS = {"rms": 539, "logistic": 6552}
FIELDS = (
    "method",
    "run_id",
    "bearing_id",
    "started_at",
    "last_flag_at",
    "flagged_snapshots",
    "target_snapshots",
    "first_target_flag_at",
    "target_lead_hours",
)


def collect_episodes(snapshots, method, score_column, threshold):
    episodes = []
    current = None
    last_flag_time = None

    for row in snapshots:
        observed_at = datetime.fromisoformat(row["observed_at"])
        if float(row[score_column]) < threshold:
            current = None
            continue

        if current is None or observed_at - last_flag_time > MAX_GAP:
            current = {
                "method": method,
                "run_id": int(row["run_id"]),
                "bearing_id": int(row["bearing_id"]),
                "started_at": row["observed_at"],
                "flagged_snapshots": 0,
                "target_snapshots": 0,
                "first_target_flag_at": "",
                "target_lead_hours": "",
            }
            episodes.append(current)

        current["last_flag_at"] = row["observed_at"]
        current["flagged_snapshots"] += 1
        if row["target"] == "1":
            current["target_snapshots"] += 1
            if not current["first_target_flag_at"]:
                current["first_target_flag_at"] = row["observed_at"]
                current["target_lead_hours"] = row["lead_hours"]

        last_flag_time = observed_at

    return episodes


def analyze(source: Path, destination: Path) -> None:
    groups = defaultdict(list)
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            groups[int(row["run_id"]), int(row["bearing_id"])].append(row)

    if len(groups) != 12 or sum(map(len, groups.values())) != 28_560:
        raise ValueError("Unexpected held-out score inventory")

    episodes = []
    for key in sorted(groups):
        snapshots = sorted(groups[key], key=lambda row: row["observed_at"])
        timestamps = {row["observed_at"] for row in snapshots}
        if len(timestamps) != len(snapshots):
            raise ValueError(f"Duplicate snapshot timestamps for {key}")
        for method, column, threshold in METHODS:
            episodes.extend(collect_episodes(snapshots, method, column, threshold))

    outside_flags = Counter()
    for episode in episodes:
        outside_flags[episode["method"]] += (
            episode["flagged_snapshots"] - episode["target_snapshots"]
        )
    if outside_flags != EXPECTED_OUTSIDE_FLAGS:
        raise ValueError(f"Grouped flags do not reconcile: {dict(outside_flags)}")

    temporary = destination.with_suffix(".csv.partial")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(episodes)
    temporary.replace(destination)

    print("Method    Run  Episodes  Target  Outside target  Defects warned")
    for method, _, _ in METHODS:
        for run_id in (1, 2, 3):
            selected = [
                episode for episode in episodes
                if episode["method"] == method and episode["run_id"] == run_id
            ]
            target = [episode for episode in selected if episode["target_snapshots"]]
            warned = {episode["bearing_id"] for episode in target}
            print(
                f"{method:<9} {run_id:>3} {len(selected):>9} {len(target):>7} "
                f"{len(selected) - len(target):>15} {len(warned):>15}"
            )

    print("Alert episodes validated: outside-target flags reconcile for both methods.")


if __name__ == "__main__":
    analyze(
        Path("data/processed/ims_held_out_scores.csv"),
        Path("data/processed/ims_alert_episodes.csv"),
    )
