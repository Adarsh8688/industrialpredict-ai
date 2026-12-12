"""Inventory timestamped IMS snapshots without reading their signal payloads."""

import argparse
from collections import Counter
import csv
from datetime import datetime
from pathlib import Path, PurePosixPath
import re
import subprocess


TIMESTAMP_FORMAT = "%Y.%m.%d.%H.%M.%S"
TIMESTAMP_NAME = re.compile(r"[0-9]{4}(?:\.[0-9]{2}){5}")
RUNS = (
    (1, "1st_test.rar", datetime(2003, 11, 25, 23, 39, 56)),
    (2, "2nd_test.rar", datetime(2004, 2, 19, 6, 22, 39)),
    (3, "3rd_test.rar", datetime(2004, 4, 4, 19, 1, 57)),
)


def list_snapshots(archive: Path) -> list[tuple[datetime, str]]:
    result = subprocess.run(
        ["tar", "-tf", str(archive)],
        check=True,
        capture_output=True,
        text=True,
    )
    snapshots = []
    seen = set()
    for member in result.stdout.splitlines():
        filename = PurePosixPath(member).name
        if not TIMESTAMP_NAME.fullmatch(filename):
            continue

        timestamp = datetime.strptime(filename, TIMESTAMP_FORMAT)
        if timestamp in seen:
            raise ValueError(f"{archive.name}: duplicate timestamp {filename}")
        seen.add(timestamp)
        snapshots.append((timestamp, member))

    if not snapshots:
        raise ValueError(f"{archive.name}: no timestamped snapshots found")

    return sorted(snapshots)


def build_inventory(archive_dir: Path, destination: Path) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".csv.partial")
    total = 0

    with temporary.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(
            [
                "run_id",
                "archive_name",
                "archive_member",
                "observed_at",
                "seconds_since_previous_snapshot",
                "readme_endpoint",
                "snapshot_status",
            ]
        )

        for run_id, archive_name, endpoint in RUNS:
            snapshots = list_snapshots(archive_dir / archive_name)
            counts = Counter()
            previous = None
            endpoint_present = False

            for timestamp, member in snapshots:
                status = (
                    "after_readme_endpoint"
                    if timestamp > endpoint
                    else "within_readme_endpoint"
                )
                gap = (
                    ""
                    if previous is None
                    else int((timestamp - previous).total_seconds())
                )
                writer.writerow(
                    [
                        run_id,
                        archive_name,
                        member,
                        timestamp.isoformat(),
                        gap,
                        endpoint.isoformat(),
                        status,
                    ]
                )
                counts[status] += 1
                endpoint_present |= timestamp == endpoint
                previous = timestamp

            total += len(snapshots)
            print(
                f"Run {run_id}: {len(snapshots):,} total | "
                f"{counts['within_readme_endpoint']:,} through README endpoint | "
                f"{counts['after_readme_endpoint']:,} after | "
                f"exact endpoint present: {endpoint_present}"
            )

    temporary.replace(destination)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    total = build_inventory(args.archive_dir, args.output)
    print(f"Wrote {total:,} snapshots to {args.output}")


if __name__ == "__main__":
    main()
