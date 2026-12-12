"""FastAPI service for the versioned IndustrialPredict AI RMS rule."""

from math import isfinite

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


RULE_VERSION = "rms-first-day-v1"
RMS_THRESHOLD = 1.5

app = FastAPI(title="IndustrialPredict AI", version="0.1.0")


class ScoreRequest(BaseModel):
    current_rms: float = Field(ge=0, allow_inf_nan=False)
    reference_rms: float = Field(gt=0, allow_inf_nan=False)


class ScoreResponse(BaseModel):
    rule_version: str
    rms_ratio: float
    threshold: float
    alert: bool
    explanation: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "rule_version": RULE_VERSION}


@app.post("/v1/score", response_model=ScoreResponse)
def score_reading(reading: ScoreRequest) -> ScoreResponse:
    ratio = reading.current_rms / reading.reference_rms
    if not isfinite(ratio):
        raise HTTPException(status_code=422, detail="RMS ratio is outside the supported range.")

    alert = ratio >= RMS_THRESHOLD
    explanation = (
        "Current RMS meets or exceeds the reference multiplier."
        if alert
        else "Current RMS is below the reference multiplier."
    )
    return ScoreResponse(
        rule_version=RULE_VERSION,
        rms_ratio=ratio,
        threshold=RMS_THRESHOLD,
        alert=alert,
        explanation=explanation,
    )
