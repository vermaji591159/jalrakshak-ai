import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import real_environment_data as red
from app.services.real_environment_data import (
    DISCHARGE_FIELDS,
    SOIL_FIELDS,
    parse_river_discharge,
    parse_soil,
    population_estimate,
    river_discharge,
    soil_moisture,
)


def test_population_pilot_estimates():
    for district in ("gorakhpur", "mahoba"):
        result = population_estimate(district)
        assert result.status == "modeled_estimate"
        assert result.estimated_population > 0
        assert result.cell_count > 0
        assert len(result.source_sha256) == 64


def test_soil_parser_preserves_missing_and_rejects_out_of_range():
    now = datetime(2026, 12, 27, 12, 30, tzinfo=timezone.utc)
    hourly = {"time": ["2026-12-27T12:00", "2026-12-27T13:00"]}
    hourly.update({field: [value, 0.8] for field, value in zip(SOIL_FIELDS, [0, None, -1, 2, 0.3])})
    time, values = parse_soil({"hourly": hourly}, now)
    assert time == "2026-12-27T12:00:00+00:00"
    assert list(values.values()) == [0, None, None, None, 0.3]


def test_soil_rejects_old_data():
    assert parse_soil({"hourly": {"time": ["2026-12-26T00:00"]}},
                      datetime(2026, 12, 27, tzinfo=timezone.utc)) == (None, {})


def test_soil_provider_failure_is_unavailable():
    red.SOIL_CACHE.clear()
    with patch("app.services.real_environment_data.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = AsyncMock(side_effect=httpx.ConnectError("offline"))
        result = asyncio.run(soil_moisture("gorakhpur"))
    assert result.status == "unavailable"
    assert result.values_m3_m3 == {}


def test_population_invalid_crs_and_missing_key_return_invalid(tmp_path: Path, monkeypatch):
    bad_dir = tmp_path / "geoshield" / "gorakhpur"
    bad_dir.mkdir(parents=True)
    bad_file = bad_dir / "worldpop_population.geojson"

    class _FakeSettings:
        data_dir = tmp_path

    monkeypatch.setattr(red, "get_settings", lambda: _FakeSettings())
    red.POP_CACHE.clear()

    bad_file.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "EPSG:3857"}},
                "features": [{"type": "Feature", "properties": {"population": 10}}],
            }
        ),
        encoding="utf-8",
    )
    assert population_estimate("gorakhpur").status == "invalid"

    # Bump mtime to avoid cache collision if filesystem granularity is coarse
    bad_file.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "properties": {"other_field": 10}}],
            }
        ),
        encoding="utf-8",
    )
    red.POP_CACHE.clear()
    assert population_estimate("gorakhpur").status == "invalid"


def test_river_discharge_parser_valid_missing_negative_bool_and_stale():
    now = datetime(2026, 12, 27, 12, 30, tzinfo=timezone.utc)
    daily = {
        "time": ["2026-12-26", "2026-12-27", "2026-12-28"],
        "river_discharge": [120.5, 145.2, 999.0],
        "river_discharge_mean": [110.0, None, 900.0],
        "river_discharge_max": [130.0, -5.0, 950.0],
        "river_discharge_min": [95.0, True, 800.0],
    }
    valid_date, values = parse_river_discharge({"daily": daily}, now)
    assert valid_date == "2026-12-27"
    assert values["river_discharge"] == 145.2
    assert values["river_discharge_mean"] is None
    assert values["river_discharge_max"] is None
    assert values["river_discharge_min"] is None

    # Rejects NaN / Inf
    daily_nan = {"time": ["2026-12-27"], **{f: [float("nan")] for f in DISCHARGE_FIELDS}}
    _, nan_vals = parse_river_discharge({"daily": daily_nan}, now)
    assert all(v is None for v in nan_vals.values())

    # Rejects data older than 3 days
    assert parse_river_discharge({"daily": {"time": ["2026-12-20"], "river_discharge": [100.0]}}, now) == (None, {})

    # Rejects future-only dates
    assert parse_river_discharge({"daily": {"time": ["2026-12-30"], "river_discharge": [100.0]}}, now) == (None, {})


def test_river_discharge_provider_failure_and_endpoint_mocked():
    red.HYDROLOGY_CACHE.clear()
    with patch("app.services.real_environment_data.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = AsyncMock(side_effect=httpx.ConnectError("offline"))
        result = asyncio.run(river_discharge("gorakhpur"))
    assert result.status == "unavailable"
    assert result.values_m3_s == {}
    assert result.units == "m³/s"
    assert result.is_official_gauge is False

    # Mocked successful response through FastAPI endpoint
    red.HYDROLOGY_CACHE.clear()
    today_str = datetime.now(timezone.utc).date().isoformat()
    fake_resp = MagicMock()
    fake_resp.raise_for_status = MagicMock()
    fake_resp.json.return_value = {
        "latitude": 26.775002,
        "longitude": 83.375,
        "elevation": 83.0,
        "daily_units": {"river_discharge": "m³/s"},
        "daily": {
            "time": [today_str],
            "river_discharge": [210.4],
            "river_discharge_mean": [195.0],
            "river_discharge_max": [240.0],
            "river_discharge_min": [180.0],
        }
    }
    with patch("app.services.real_environment_data.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = AsyncMock(return_value=fake_resp)
        resp = TestClient(app).get("/api/v1/geoshield/hydrology/gorakhpur")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "modeled_estimate"
    assert body["values_m3_s"]["river_discharge"] == 210.4
    assert body["units"] == "m³/s"
    assert body["grid_latitude"] == pytest.approx(26.775002)
    assert body["grid_longitude"] == pytest.approx(83.375)
    assert body["grid_elevation_m"] == 83.0
    assert body["is_official_gauge"] is False
    assert "GloFAS" in body["model_name"]
    assert "CWC" in body["limitation"]

    # Rejects unexpected unit mismatch from provider
    red.HYDROLOGY_CACHE.clear()
    bad_unit_resp = MagicMock()
    bad_unit_resp.raise_for_status = MagicMock()
    bad_unit_resp.json.return_value = {
        "latitude": 26.775002,
        "longitude": 83.375,
        "daily_units": {"river_discharge": "ft³/s"},
        "daily": {"time": [today_str], "river_discharge": [100.0]},
    }
    with patch("app.services.real_environment_data.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = AsyncMock(return_value=bad_unit_resp)
        bad_res = asyncio.run(river_discharge("gorakhpur"))
    assert bad_res.status == "unavailable"
    assert "Unexpected GloFAS unit" in bad_res.limitation
    red.HYDROLOGY_CACHE.clear()
