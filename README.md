# IndustrialPredict AI

Predictive Maintenance and Manufacturing Intelligence

IndustrialPredict AI uses measured bearing vibration to help maintenance
planners prioritize inspections. The evaluation will measure warning lead
time, failures detected, and false alerts on held-out experiment runs.

## Dataset

The IMS Bearings experiments were provided by the Center for Intelligent
Maintenance Systems at the University of Cincinnati and are hosted by NASA.
The archive and its download manifest are stored under data/raw/.

[IMS Bearings dataset](https://data.nasa.gov/dataset/ims-bearings)

## Development

From the repository root in PowerShell, run:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
    .\.venv\Scripts\python.exe -m pytest -q
