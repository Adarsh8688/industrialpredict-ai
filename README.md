# IndustrialPredict AI

Predictive Maintenance and Manufacturing Intelligence

IndustrialPredict AI uses measured bearing vibration to help maintenance
planners prioritize inspections. The project compares an RMS vibration threshold with logistic regression on three held-out IMS bearing experiments.

## Results

| Measure | RMS rule | Logistic regression |
|---|---:|---:|
| Documented defects warned | 3 of 4 | 3 of 4 |
| Alert episodes | 62 | 1,208 |
| Episodes outside the warning window | 56 | 1,194 |
| Estimated scenario cost | €14,300 | €186,200 |

Both methods missed the defect in Run 3, Bearing 3. The RMS rule produced 1,146 fewer alert episodes while warning about the same three defects. Assuming one €150 inspection per episode and €5,000 per missed defect, the estimated cost difference was €171,900 across these experiments.

## Dashboard

Open [Streamlit](http://127.0.0.1:58501/) or [FastAPI Swagger UI](http://127.0.0.1:58000/docs). In **Bearing Replay**, select **Run 1** and **Bearing 3**. The expected result is **1,999 readings**, **36 flagged readings**, and a **3.97× peak RMS ratio**.

| Open | What you can do |
|---|---|
| [Power BI dashboard](powerbi/IndustrialPredict_AI.pbix) | Download the report and explore all three pages in Power BI Desktop. |
| [Streamlit dashboard](http://127.0.0.1:58501/) | Open Bearing Replay and select Run 1, Bearing 3 to explore the vibration trend. |
| [FastAPI Swagger UI](http://127.0.0.1:58000/docs) | Test a bearing reading using `POST /v1/score`. |

For Streamlit and FastAPI, first follow [Run the local dashboard](#run-the-local-dashboard) to start Docker on your computer.

![IndustrialPredict AI Executive Overview showing bearing alerts and vibration trends](docs/screenshots/powerbi/01_executive_overview.png)

The Power BI report covers executive monitoring, bearing diagnostics, and model costs. The Streamlit app lets users replay vibration readings by run and bearing. The FastAPI service scores an individual reading against the RMS threshold.

## Dataset

The IMS Bearings experiments were provided by the Center for Intelligent
Maintenance Systems at the University of Cincinnati and are hosted by NASA.
The archive and its download manifest are stored under data/raw/.

[IMS Bearings dataset](https://data.nasa.gov/dataset/ims-bearings)

## Development

From the repository root in PowerShell, run:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e ".[dev]" -r .\apps\api\requirements.txt "httpx>=0.27,<0.29"
    .\.venv\Scripts\python.exe -m pytest -q


## Generate the bearing replay data

For a fresh clone, use Python 3.12, Docker Desktop, and a `tar` executable
that supports RAR archives. Run the Development setup above first.

Download the IMS Bearings dataset linked above. Extract the outer package
and place `1st_test.rar`, `2nd_test.rar`, and `3rd_test.rar` together in
`data/interim/ims/`. Keep those three inner archives intact.

Create a `.env` file in the project root and set `POSTGRES_PASSWORD` to a
local development password. Run the following commands from the project root.

### 1. Build the channel features

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -e ".[model]"
& $python -m industrialpredict_ai.ims_inventory --archive-dir data/interim/ims --output data/interim/ims/snapshot_inventory.csv
& $python -m industrialpredict_ai.ims_bulk_features --inventory data/interim/ims/snapshot_inventory.csv --archive-dir data/interim/ims --output data/processed/ims_channel_features.csv
```

### 2. Create and export the bearing snapshots

```powershell
docker compose -p industrialpredict-ai -f compose.yaml up -d --wait postgres

$compose = @('compose', '-p', 'industrialpredict-ai', '-f', 'compose.yaml')
docker @compose cp data/processed/ims_channel_features.csv postgres:/tmp/ims_channel_features.csv
docker @compose cp sql/load_ims_features.sql postgres:/tmp/load_ims_features.sql
docker @compose cp sql/explore_ims_bearings.sql postgres:/tmp/explore_ims_bearings.sql

$psql = @('exec', '-T', 'postgres', 'psql', '-U', 'industrialpredict', '-d', 'industrialpredict', '-v', 'ON_ERROR_STOP=1')
docker @compose @psql -f /tmp/load_ims_features.sql
docker @compose @psql -f /tmp/explore_ims_bearings.sql
docker @compose @psql -c "\copy (SELECT run_id, observed_at, bearing_id, max_channel_rms, max_channel_peak FROM analytics.ims_bearing_snapshots ORDER BY run_id, bearing_id, observed_at) TO '/tmp/ims_bearing_snapshots.csv' WITH CSV HEADER"
docker @compose cp postgres:/tmp/ims_bearing_snapshots.csv data/processed/ims_bearing_snapshots.csv
```

### 3. Generate the held-out scores

```powershell
.\.venv\Scripts\python.exe -m industrialpredict_ai.ims_model_comparison
```

The expected output is `data/processed/ims_held_out_scores.csv` with
28,560 scored readings. If this file already exists from a completed run,
continue directly to the dashboard.

## Run the local dashboard

With Docker Desktop running and `POSTGRES_PASSWORD` set in `.env`, run:

```powershell
docker compose -p industrialpredict-ai -f compose.yaml -f compose.api.yaml -f compose.dashboard.yaml up -d --build --wait
```
