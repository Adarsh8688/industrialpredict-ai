"""Explain an RMS alert and compare illustrative inspection costs."""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path

DEFECTS = {(1, 3), (1, 4), (2, 1), (3, 3)}

RMS_THRESHOLD = 1.5
METHODS = ("rms", "logistic")


def build_report(data_dir: Path, inspection_cost: Decimal, miss_cost: Decimal) -> dict:
    with (data_dir / "ims_alert_episodes.csv").open(encoding="utf-8", newline="") as stream:
        episodes = list(csv.DictReader(stream))

    totals = {}
    for method in METHODS:
        selected = [episode for episode in episodes if episode["method"] == method]
        targets = [episode for episode in selected if int(episode["target_snapshots"]) > 0]
        warned = {(int(row["run_id"]), int(row["bearing_id"])) for row in targets}
        if not selected or not warned <= DEFECTS:
            raise ValueError(f"Unexpected episode inventory for {method}")

        misses = len(DEFECTS - warned)
        total_cost = len(selected) * inspection_cost + misses * miss_cost
        totals[method] = {
            "alert_episodes": len(selected),
            "outside_target_episodes": len(selected) - len(targets),
            "defects_warned": len(warned),
            "missed_defects": misses,
            "scenario_cost_eur": f"{total_cost:.2f}",
        }

    with (data_dir / "ims_held_out_scores.csv").open(encoding="utf-8", newline="") as stream:
        qualifying = [
            row for row in csv.DictReader(stream)
            if row["run_id"] == "1"
            and row["bearing_id"] == "3"
            and row["target"] == "1"
            and float(row["rms_ratio"]) >= RMS_THRESHOLD
        ]

    first_flag = min(qualifying, key=lambda row: row["observed_at"])
    rms_ratio = float(first_flag["rms_ratio"])
    return {
        "assumptions": {
            "inspection_cost_eur": f"{inspection_cost:.2f}",
            "missed_defect_cost_eur": f"{miss_cost:.2f}",
            "inspections_per_episode": 1,
            "currency": "EUR",
        },
        "methods": totals,
        "rms_alert_example": {
            "run_id": 1,
            "bearing_id": 3,
            "observed_at": first_flag["observed_at"],
            "rms_ratio_to_first_day_mean": round(rms_ratio, 4),
            "rms_alert_threshold": RMS_THRESHOLD,
            "ratio_above_threshold": round(rms_ratio - RMS_THRESHOLD, 4),
            "hours_to_documented_endpoint": round(float(first_flag["lead_hours"]), 2),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspection-eur", type=Decimal, default=Decimal("150"))
    parser.add_argument("--missed-defect-eur", type=Decimal, default=Decimal("5000"))
    args = parser.parse_args()
    for cost in (args.inspection_eur, args.missed_defect_eur):
        if not cost.is_finite() or cost < 0:
            parser.error("Costs must be finite and nonnegative.")

    data_dir = Path("data/processed")
    report = build_report(data_dir, args.inspection_eur, args.missed_defect_eur)
    output = data_dir / "ims_cost_scenario.json"
    payload = json.dumps(report, indent=2) + "\n"
    temporary = output.with_suffix(".json.partial")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(output)
    print(payload, end="")
    print(f"Cost scenario and alert explanation saved to {output}")


if __name__ == "__main__":
    main()
