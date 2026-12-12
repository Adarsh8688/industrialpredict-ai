"""Validate IMS vibration snapshots and calculate per-channel features."""

import argparse
import csv
from math import fsum, isfinite, sqrt
from pathlib import Path
import subprocess


EXPECTED_ROWS = 20_480
CHANNELS_PER_BEARING = {1: 2, 2: 1, 3: 1}
EXPECTED_RUNS = (1, 2, 3)
FEATURE_COLUMNS = (
    "run_id",
    "observed_at",
    "bearing_id",
    "channel",
    "sample_count",
    "rms",
    "std_dev",
    "absolute_peak",
    "crest_factor",
)


def parse_snapshot(text: str, expected_channels: int) -> list[list[float]]:
    channels = [[] for _ in range(expected_channels)]
    for row_number, line in enumerate(text.splitlines(), start=1):
        fields = line.split()
        if len(fields) != expected_channels:
            raise ValueError(f"Row {row_number}: expected {expected_channels} columns")
        values = [float(field) for field in fields]
        if not all(isfinite(value) for value in values):
            raise ValueError(f"Row {row_number}: non-finite vibration reading")
        for channel, value in zip(channels, values):
            channel.append(value)

    if len(channels[0]) != EXPECTED_ROWS:
        raise ValueError(f"Expected {EXPECTED_ROWS:,} rows, found {len(channels[0]):,}")
    return channels


def channel_features(values: list[float]) -> tuple[float, float, float, float | None]:
    count = len(values)
    mean = fsum(values) / count
    rms = sqrt(fsum(value * value for value in values) / count)
    std_dev = sqrt(fsum((value - mean) ** 2 for value in values) / count)
    peak = max(abs(value) for value in values)
    crest_factor = peak / rms if rms else None
    return rms, std_dev, peak, crest_factor


def write_pilot_features(
    inventory: Path, archive_dir: Path, destination: Path
) -> int:
    with inventory.open(encoding="utf-8", newline="") as source:
        documented = [
            row for row in csv.DictReader(source)
            if row["snapshot_status"] == "within_readme_endpoint"
        ]

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".csv.partial")
    feature_count = 0

    with temporary.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(FEATURE_COLUMNS)

        for run_id in EXPECTED_RUNS:
            snapshots = sorted(
                (row for row in documented if int(row["run_id"]) == run_id),
                key=lambda row: row["observed_at"],
            )
            if len(snapshots) < 3:
                raise ValueError(f"Run {run_id}: expected at least three snapshots")

            channels_per_bearing = CHANNELS_PER_BEARING[run_id]
            for index in (0, len(snapshots) // 2, len(snapshots) - 1):
                snapshot = snapshots[index]
                archive = archive_dir / snapshot["archive_name"]
                member = snapshot["archive_member"]
                result = subprocess.run(
                    ["tar", "-xOf", str(archive), "--", member],
                    check=True,
                    capture_output=True,
                    encoding="ascii",
                )

                try:
                    channels = parse_snapshot(result.stdout, 4 * channels_per_bearing)
                except ValueError as error:
                    raise ValueError(f"{archive.name}/{member}: {error}") from error

                for channel_number, values in enumerate(channels, start=1):
                    bearing_id = (channel_number - 1) // channels_per_bearing + 1
                    writer.writerow(
                        (
                            run_id,
                            snapshot["observed_at"],
                            bearing_id,
                            channel_number,
                            len(values),
                            *channel_features(values),
                        )
                    )
                    feature_count += 1

                print(
                    f"Run {run_id} | {snapshot['observed_at']} | "
                    f"{len(channels[0]):,} samples x {len(channels)} channels",
                    flush=True,
                )

    temporary.replace(destination)
    return feature_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    count = write_pilot_features(args.inventory, args.archive_dir, args.output)
    print(f"Wrote {count} feature rows to {args.output}")


if __name__ == "__main__":
    main()
