"""Build the channel-level feature table for the documented IMS experiments."""

import argparse
from collections import Counter
import csv
from pathlib import Path, PurePosixPath
import subprocess
from tempfile import TemporaryDirectory

from industrialpredict_ai.ims_features import (
    CHANNELS_PER_BEARING,
    EXPECTED_RUNS,
    FEATURE_COLUMNS,
    channel_features,
    parse_snapshot,
)


EXPECTED_SNAPSHOTS = {1: 2_156, 2: 984, 3: 4_448}


def extract_members(archive: Path, members: list[str], work_dir: Path) -> Path:
    for member in members:
        path = PurePosixPath(member)
        if path.is_absolute() or ".." in path.parts or "\\" in member or ":" in member:
            raise ValueError(f"Unexpected archive path: {member!r}")

    extracted = work_dir / "snapshots"
    extracted.mkdir()
    member_list = work_dir / "members.txt"
    with member_list.open("w", encoding="ascii", newline="\n") as output:
        output.writelines(f"{member}\n" for member in members)

    command = [
        "tar", "-xvf", str(archive.resolve()), "-C", str(extracted.resolve()),
        "-T", str(member_list.resolve()),
    ]
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    ) as process:
        assert process.stdout is not None
        recent_lines = []
        for number, line in enumerate(process.stdout, start=1):
            recent_lines.append(line.rstrip())
            if len(recent_lines) > 8:
                recent_lines.pop(0)
            if number % 250 == 0:
                print(f"  Archive messages: {number:,}", flush=True)

        return_code = process.wait()
        if return_code:
            details = "\n".join(recent_lines)
            raise RuntimeError(f"tar failed for {archive.name} ({return_code}):\n{details}")
    return extracted


def build_features(inventory: Path, archive_dir: Path, destination: Path) -> None:
    with inventory.open(encoding="utf-8", newline="") as source:
        documented = [
            row for row in csv.DictReader(source)
            if row["snapshot_status"] == "within_readme_endpoint"
        ]

    counts = Counter(int(row["run_id"]) for row in documented)
    if counts != EXPECTED_SNAPSHOTS:
        raise ValueError(f"Unexpected inventory counts: {dict(counts)}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_csv = destination.with_suffix(".csv.partial")
    keys = set()
    feature_counts = Counter()

    with temporary_csv.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(FEATURE_COLUMNS)

        for run_id in EXPECTED_RUNS:
            snapshots = sorted(
                (row for row in documented if int(row["run_id"]) == run_id),
                key=lambda row: row["observed_at"],
            )
            archive_names = {row["archive_name"] for row in snapshots}
            if len(archive_names) != 1:
                raise ValueError(f"Run {run_id}: expected exactly one archive")
            archive = archive_dir / archive_names.pop()

            members = [row["archive_member"] for row in snapshots]
            if len(set(members)) != len(members):
                raise ValueError(f"Run {run_id}: duplicate archive members")

            channels_per_bearing = CHANNELS_PER_BEARING[run_id]
            print(f"Run {run_id}: extracting {len(snapshots):,} snapshots", flush=True)

            with TemporaryDirectory(prefix="ims-run-") as temp:
                extracted = extract_members(archive, members, Path(temp))

                for number, snapshot in enumerate(snapshots, start=1):
                    member = snapshot["archive_member"]
                    path = extracted.joinpath(*PurePosixPath(member).parts)
                    try:
                        channels = parse_snapshot(
                            path.read_text(encoding="ascii"), 4 * channels_per_bearing
                        )
                    except (OSError, ValueError) as error:
                        raise ValueError(f"{archive.name}/{member}: {error}") from error

                    observed_at = snapshot["observed_at"]
                    for channel, values in enumerate(channels, start=1):
                        key = (run_id, observed_at, channel)
                        if key in keys:
                            raise ValueError(f"Duplicate feature key: {key}")
                        keys.add(key)

                        bearing_id = (channel - 1) // channels_per_bearing + 1
                        writer.writerow(
                            (
                                run_id, observed_at, bearing_id, channel, len(values),
                                *channel_features(values),
                            )
                        )
                        feature_counts[run_id] += 1

                    if number % 500 == 0 or number == len(snapshots):
                        print(f"  Processed {number:,}/{len(snapshots):,}", flush=True)

    expected_features = {
        run_id: count * 4 * CHANNELS_PER_BEARING[run_id]
        for run_id, count in EXPECTED_SNAPSHOTS.items()
    }
    if feature_counts != expected_features:
        raise ValueError(f"Unexpected feature counts: {dict(feature_counts)}")

    temporary_csv.replace(destination)
    for run_id in EXPECTED_RUNS:
        print(f"Run {run_id}: {feature_counts[run_id]:,} feature rows")
    print(f"Bulk feature validation passed: {len(keys):,} unique rows in {destination}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build_features(args.inventory, args.archive_dir, args.output)


if __name__ == "__main__":
    main()
