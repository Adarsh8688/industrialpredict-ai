"""Streamlit dashboard for the IndustrialPredict AI maintenance replay."""

import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

import streamlit as st


RULE_VERSION = "rms-first-day-v1"
THRESHOLD = 1.5
RESULTS = (
    {"Method": "RMS rule", "Alert episodes": 62, "Outside target": 56, "Defects warned": 3},
    {"Method": "Logistic regression", "Alert episodes": 1208, "Outside target": 1194, "Defects warned": 3},
)
DOCUMENTED_DEFECTS = 4


def score_reading(current_rms: float, reference_rms: float) -> tuple[dict, str]:
    endpoint = os.environ.get("INDUSTRIALPREDICT_API_URL", "").rstrip("/")
    if endpoint:
        payload = json.dumps(
            {"current_rms": current_rms, "reference_rms": reference_rms}
        ).encode("utf-8")
        request = Request(
            f"{endpoint}/v1/score",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=4) as response:
                return json.load(response), "Source: FastAPI"
        except (URLError, TimeoutError, ValueError):
            source = "Source: local rule. The API did not return a usable response."
    else:
        source = "Source: local rule."

    ratio = current_rms / reference_rms
    return {
        "rms_ratio": ratio,
        "threshold": THRESHOLD,
        "alert": ratio >= THRESHOLD,
        "rule_version": RULE_VERSION,
    }, source


st.set_page_config(page_title="IndustrialPredict AI", layout="wide")
st.title("IndustrialPredict AI")
st.caption("Smart Factory & Predictive Maintenance")

warning_metric, episode_metric, missed_metric = st.columns(3)
warning_metric.metric("Documented defects warned", "3 of 4")
episode_metric.metric("RMS alert episodes", "62")
missed_metric.metric("Missed defects", "1")

replay, score_tab, evaluation_tab, cost_tab = st.tabs(
    ["Bearing Replay", "Score a reading", "Evaluation", "Cost scenario"]
)


@st.cache_data
def load_replay_scores(path, modified_at):
    import pandas as pd
    return pd.read_csv(path, parse_dates=["observed_at"])


with replay:
    st.subheader("Vibration Trend vs. Alert Threshold")
    path = "ims_held_out_scores.csv"
    if not os.path.isfile(path):
        path = "data/processed/" + path

    if os.path.isfile(path):
        readings = load_replay_scores(path, os.stat(path).st_mtime_ns)
        run_col, bearing_col = st.columns(2)
        run = run_col.selectbox("Experiment Run", sorted(readings.run_id.unique()))
        run_data = readings[readings.run_id == run]
        bearings = sorted(run_data.bearing_id.unique())
        bearing = bearing_col.selectbox(
            "Bearing", bearings, index=bearings.index(3) if 3 in bearings else 0
        )
        chart = run_data.loc[
            run_data.bearing_id == bearing, ["observed_at", "rms_ratio"]
        ].sort_values("observed_at").rename(columns={"rms_ratio": "RMS Ratio"})
        ratio = chart["RMS Ratio"]
        chart["Alert Threshold"] = THRESHOLD

        total, flagged, peak = st.columns(3)
        total.metric("Total Readings", f"{len(ratio):,}")
        flagged.metric("Flagged Readings", int(ratio.ge(THRESHOLD).sum()))
        peak.metric("Peak RMS Ratio", f"{ratio.max():.2f}x")
        st.line_chart(
            chart, x="observed_at", y=["RMS Ratio", "Alert Threshold"],
            color=["#0B766E", "#E49312"], height=350,
        )
        st.caption(
            f"Readings at or above {THRESHOLD:.2f}x the first-day mean are flagged. "
            "The summary above the tabs covers all runs."
        )
    else:
        st.info("The scored CSV is required to show the vibration trend.")


with score_tab:
    st.caption("Demo inputs. Enter current and reference vibration RMS in the same units.")
    with st.form("score_reading"):
        current = st.number_input(
            "Current RMS", min_value=0.0, max_value=1000.0, value=0.16304,
            format="%.5f",
        )
        reference = st.number_input(
            "First-day mean RMS", min_value=0.00001, max_value=1000.0, value=0.1,
            format="%.5f",
        )
        submitted = st.form_submit_button("Score reading", type="primary")

    if submitted:
        score, source = score_reading(current, reference)
        if score["alert"]:
            st.warning("Inspection alert")
        else:
            st.success("Below the inspection threshold")
        ratio_col, threshold_col = st.columns(2)
        ratio_col.metric("Current RMS / reference RMS", f'{score["rms_ratio"]:.4f}x')
        threshold_col.metric("Alert threshold", f'{score["threshold"]:.2f}x')
        st.caption(f'{source} Rule version: {score["rule_version"]}.')

with evaluation_tab:
    st.subheader("Held-out experiment results")
    st.dataframe(list(RESULTS), hide_index=True)
    st.write(
        "Both methods missed run 3, bearing 3. Episode counts use consecutive "
        "flagged readings for the same bearing, with a new episode after a gap "
        "of more than 30 minutes or a below-threshold reading."
    )
    st.caption(
        "Source: three IMS Bearings test-rig experiments. Warning targets "
        "are measured against the documented experiment endpoints."
    )

with cost_tab:
    st.subheader("Inspection cost scenario")
    st.caption("Illustrative euro assumptions. Each alert episode represents one inspection.")
    inspection = st.number_input("Cost per inspection (EUR)", min_value=0, value=150, step=10)
    missed = st.number_input("Cost per missed defect (EUR)", min_value=0, value=5000, step=100)
    for column, result in zip(st.columns(2), RESULTS, strict=True):
        misses = DOCUMENTED_DEFECTS - result["Defects warned"]
        cost = result["Alert episodes"] * inspection + misses * missed
        column.metric(result["Method"], f"EUR {cost:,}")
