"""Contract tests for the IndustrialPredict AI scoring API."""

from fastapi.testclient import TestClient
import pytest

from apps.api.main import app


client = TestClient(app)


def test_health_reports_active_rule_version():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "rule_version": "rms-first-day-v1",
    }


@pytest.mark.parametrize(
    ("current_rms", "ratio", "alert"),
    [(1.2, 1.2, False), (1.5, 1.5, True), (1.6304, 1.6304, True)],
)
def test_score_applies_inclusive_rms_threshold(current_rms, ratio, alert):
    response = client.post(
        "/v1/score", json={"current_rms": current_rms, "reference_rms": 1.0}
    )
    assert response.status_code == 200
    result = response.json()
    assert result["rule_version"] == "rms-first-day-v1"
    assert result["threshold"] == 1.5
    assert result["rms_ratio"] == pytest.approx(ratio)
    assert result["alert"] is alert
    assert result["explanation"]


@pytest.mark.parametrize(
    "payload",
    [
        {"current_rms": 0.1, "reference_rms": 0},
        {"current_rms": -0.1, "reference_rms": 0.1},
        {"current_rms": 0.1},
    ],
)
def test_score_rejects_invalid_input(payload):
    response = client.post("/v1/score", json=payload)
    assert response.status_code == 422
