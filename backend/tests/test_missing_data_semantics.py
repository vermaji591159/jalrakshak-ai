"""
Regression test suite for Milestone 7.2 Missing-Data Semantics.
Verifies scientific invariants:
1. Missing rainfall remains null (None in Python, null in JSON).
2. Genuine zero rainfall remains 0.0.
3. DATA_PENDING cannot produce a fabricated risk score.
4. Missing values cannot contaminate climatological averages.
5. Existing pilot-district results remain unchanged.
"""

import pytest
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.engine.indicators import (
    calculate_cumulative_rainfall,
    calculate_rainfall_anomaly,
    count_wet_days,
    calculate_max_consecutive_dry_days,
    calculate_historical_percentile,
)
from app.engine.flood_engine import FloodRiskEngine
from app.engine.drought_engine import DroughtRiskEngine
from app.pipeline.precipitation_pipeline import PrecipitationIngestionService
from app.pipeline.spatial_aggregation import SpatialAggregator

client = TestClient(app)


# ==============================================================================
# INVARIANT 1: Missing rainfall remains null
# ==============================================================================
def test_missing_rainfall_remains_null_in_indicators():
    """All-NaN / missing observation slices return None, never 0.0."""
    df_missing = pd.DataFrame({
        "date": pd.date_range("2026-10-01", periods=7),
        "rainfall_mm": [None, np.nan, None, np.nan, None, np.nan, None],
    })
    result = calculate_cumulative_rainfall(df_missing, window_days=7)
    assert result is None, f"Expected None for missing observations, got {result}"

    wet_days = count_wet_days(df_missing, window_days=7)
    assert wet_days is None, f"Expected None for wet days on missing series, got {wet_days}"

    dry_days = calculate_max_consecutive_dry_days(df_missing, window_days=7)
    assert dry_days is None, f"Expected None for dry days on missing series, got {dry_days}"


def test_missing_rainfall_remains_null_in_dashboard_api():
    """Candidate districts with unlinked telemetry return null for metric values and is_data_available=False."""
    resp = client.get("/api/v1/dashboard?location=lucknow")
    assert resp.status_code == 200
    data = resp.json()
    assert data["data_mode"] == "DATA_PENDING"
    assert data["is_data_available"] is False

    for card in data["metric_cards"]:
        assert card["value"] is None, f"Card '{card['title']}' value must be null for candidate district, got {card['value']}"
        assert card["delta_percentage"] is None
        assert card["is_positive_delta"] is None
        assert card["is_data_available"] is False
        assert card["hazard_type"] == "pending"


def test_missing_rainfall_ingestion_service_preserves_missing():
    """PrecipitationIngestionService validates None/NaN as (None, 'missing')."""
    val, status = PrecipitationIngestionService.validate_observation(None)
    assert val is None
    assert status == "missing"

    val_nan, status_nan = PrecipitationIngestionService.validate_observation(float("nan"))
    assert val_nan is None
    assert status_nan == "missing"


# ==============================================================================
# INVARIANT 2: Genuine zero rainfall remains 0.0
# ==============================================================================
def test_genuine_zero_rainfall_remains_zero_in_indicators():
    """Genuine observed zero rainfall (0.0) is preserved as 0.0 and distinct from missing."""
    df_zero = pd.DataFrame({
        "date": pd.date_range("2026-10-01", periods=7),
        "rainfall_mm": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    })
    result = calculate_cumulative_rainfall(df_zero, window_days=7)
    assert result == 0.0
    assert isinstance(result, float)
    assert result is not None

    # Anomaly for 0.0 against baseline 50.0 should be -100.0% departure
    anomaly = calculate_rainfall_anomaly(0.0, baseline_mean_mm=50.0)
    assert anomaly == -100.0

    wet = count_wet_days(df_zero, window_days=7)
    assert wet == 0

    dry = calculate_max_consecutive_dry_days(df_zero, window_days=7)
    assert dry == 7


def test_genuine_zero_rainfall_ingestion_service():
    """PrecipitationIngestionService validates 0.0 as (0.0, 'zero_precipitation')."""
    val, status = PrecipitationIngestionService.validate_observation(0.0)
    assert val == 0.0
    assert isinstance(val, float)
    assert status == "zero_precipitation"


# ==============================================================================
# INVARIANT 3: DATA_PENDING cannot produce a fabricated risk score
# ==============================================================================
def test_data_pending_cannot_produce_fabricated_flood_risk():
    """Evaluating flood risk on unlinked candidate district returns risk_level='pending', not 'low'."""
    cand_info = {
        "id": "lucknow",
        "name": "Lucknow",
        "hindi_name": "लखनऊ",
        "lat": 26.8467,
        "lng": 80.9462,
        "elevation_m": 123.0,
        "river_basin": "Gomti River Basin",
        "region": "Central Plain",
        "is_pilot": False,
    }
    empty_df = pd.DataFrame(columns=["date", "rainfall_mm"])

    eval_result = FloodRiskEngine.evaluate(cand_info, empty_df)
    assert eval_result.risk_level == "pending", f"Must NOT fabricate risk score, got {eval_result.risk_level}"
    assert eval_result.data_mode == "DATA_PENDING"
    assert eval_result.is_data_available is False

    for ind in eval_result.indicators:
        assert ind.value is None, f"Indicator {ind.indicator_id} value must be null, got {ind.value}"
        assert ind.is_data_available is False
        assert ind.quality_status == "missing"


def test_data_pending_cannot_produce_fabricated_drought_risk():
    """Evaluating drought risk on unlinked candidate district returns risk_level='pending', not 'low'."""
    cand_info = {
        "id": "patna",
        "name": "Patna",
        "hindi_name": "पटना",
        "lat": 25.5941,
        "lng": 85.1376,
        "elevation_m": 53.0,
        "river_basin": "Middle Ganga Basin",
        "region": "South Bihar Plain",
        "is_pilot": False,
    }
    empty_df = pd.DataFrame(columns=["date", "rainfall_mm"])

    eval_result = DroughtRiskEngine.evaluate(cand_info, empty_df)
    assert eval_result.risk_level == "pending", f"Must NOT fabricate risk score, got {eval_result.risk_level}"
    assert eval_result.data_mode == "DATA_PENDING"
    assert eval_result.is_data_available is False

    for ind in eval_result.indicators:
        assert ind.value is None, f"Indicator {ind.indicator_id} value must be null, got {ind.value}"
        assert ind.is_data_available is False
        assert ind.quality_status == "missing"


def test_verified_map_layers_marks_candidates_as_pending():
    """In verified mode, candidate districts report pending risk and null anomalies."""
    resp = client.get("/api/v1/map/layers?layer=flood&mode=verified")
    assert resp.status_code == 200
    data = resp.json()

    candidates = [d for d in data["districts"] if not d["is_pilot"]]
    assert len(candidates) > 0

    for cand in candidates:
        assert cand["flood_risk"] == "pending"
        assert cand["drought_risk"] == "pending"
        assert cand["rainfall_anomaly_pct"] is None
        assert cand["spi3"] is None
        assert cand["is_data_available"] is False
        assert cand["data_quality"] == "data_pending"


# ==============================================================================
# INVARIANT 4: Missing values cannot contaminate climatological averages
# ==============================================================================
def test_missing_values_excluded_from_cumulative_and_anomalies():
    """Intermittent missing values are excluded, not coerced to 0 that would drag down totals."""
    df_partial = pd.DataFrame({
        "date": pd.date_range("2026-10-01", periods=5),
        "rainfall_mm": [10.0, None, 20.0, np.nan, 30.0],
    })
    # Valid sum should be 10 + 20 + 30 = 60.0
    total = calculate_cumulative_rainfall(df_partial, window_days=5)
    assert total == 60.0

    # Wet days count should evaluate only non-null values
    wet = count_wet_days(df_partial, threshold_mm=2.5, window_days=5)
    assert wet == 3


def test_spatial_aggregation_skips_missing_grid_cells():
    """Grid observations with None/NaN rainfall are skipped and do not pull down area-weighted mean."""
    grid_obs = [
        {"lat": 26.76, "lng": 83.37, "rainfall_mm": 50.0},
        {"lat": 26.75, "lng": 83.36, "rainfall_mm": None},  # Missing cell
        {"lat": 26.77, "lng": 83.38, "rainfall_mm": 50.0},
    ]
    res = SpatialAggregator.aggregate_gridded_precipitation("district-gorakhpur", grid_obs)
    assert res["area_weighted_rainfall_mm"] == 50.0
    assert res["cells_intersected"] == 2


# ==============================================================================
# INVARIANT 5: Existing pilot-district results remain unchanged
# ==============================================================================
def test_pilot_district_gorakhpur_flood_risk_unimpaired():
    """Verified and Demo Gorakhpur flood evaluations retain exact scientific outputs."""
    # Demo mode: Prototype fixtures simulate active monsoon surge
    resp_demo = client.get("/api/v1/risk/flood?location=gorakhpur&mode=demo")
    assert resp_demo.status_code == 200
    data_demo = resp_demo.json()
    assert data_demo["data_mode"] == "DEMONSTRATION"
    assert data_demo["is_data_available"] is True
    assert data_demo["risk_level"] == "high"
    r7d_demo = next(i for i in data_demo["indicators"] if i["indicator_id"] == "flood_precip_7d_accum")
    assert r7d_demo["value"] is not None
    assert r7d_demo["value"] >= 180.0
    assert r7d_demo["is_data_available"] is True

    # Verified mode: Evaluates genuine CHIRPS observations
    resp_ver = client.get("/api/v1/risk/flood?location=gorakhpur&mode=verified")
    assert resp_ver.status_code == 200
    data_ver = resp_ver.json()
    assert data_ver["data_mode"] == "CACHED_VERIFIED"
    assert data_ver["is_data_available"] is True
    assert data_ver["location"]["name"] == "Gorakhpur"
    assert data_ver["location"]["is_pilot"] is True
    r7d_ver = next(i for i in data_ver["indicators"] if i["indicator_id"] == "flood_precip_7d_accum")
    assert r7d_ver["value"] is not None
    assert r7d_ver["is_data_available"] is True


def test_pilot_district_mahoba_drought_risk_unimpaired():
    """Verified and Demo Mahoba drought evaluations retain exact scientific outputs."""
    # Demo mode: Prototype fixture
    resp_demo = client.get("/api/v1/risk/drought?location=mahoba&mode=demo")
    assert resp_demo.status_code == 200
    data_demo = resp_demo.json()
    assert data_demo["data_mode"] == "DEMONSTRATION"
    assert data_demo["is_data_available"] is True
    assert data_demo["risk_level"] in ["moderate", "high"]
    r90d_demo = next(i for i in data_demo["indicators"] if i["indicator_id"] == "drought_precip_90d_accum")
    assert r90d_demo["value"] is not None
    assert r90d_demo["is_data_available"] is True

    # Verified mode: Evaluates genuine CHIRPS observations
    resp_ver = client.get("/api/v1/risk/drought?location=mahoba&mode=verified")
    assert resp_ver.status_code == 200
    data_ver = resp_ver.json()
    assert data_ver["data_mode"] == "CACHED_VERIFIED"
    assert data_ver["is_data_available"] is True
    assert data_ver["risk_level"] in ["moderate", "high"]
    assert data_ver["location"]["name"] == "Mahoba"
    assert data_ver["location"]["is_pilot"] is True
    r90d_ver = next(i for i in data_ver["indicators"] if i["indicator_id"] == "drought_precip_90d_accum")
    assert r90d_ver["value"] is not None
    assert r90d_ver["is_data_available"] is True


def test_dashboard_overview_pilot_defaults():
    """Dashboard default overview returns is_data_available=True and valid metrics for pilots."""
    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_data_available"] is True
    assert len(data["metric_cards"]) == 4

    for card in data["metric_cards"]:
        assert card["value"] is not None
        assert card["is_data_available"] is True


# ==============================================================================
# INVARIANT 6: Missing values break dry spells, return None for SPI-3, and stay missing in trends
# ==============================================================================
def test_missing_day_breaks_consecutive_dry_spell():
    """A missing day between dry days must NOT stitch two separate dry spells together."""
    df_gap = pd.DataFrame({
        "date": pd.date_range("2026-10-01", periods=5),
        "rainfall_mm": [0.0, 0.0, np.nan, 0.0, 0.0],
    })
    assert calculate_max_consecutive_dry_days(df_gap, window_days=5) == 2


def test_spi_3_returns_none_when_insufficient_or_sparse():
    """SPI-3 returns None (never 0.0) when series has <3 months or no 3 consecutive valid months."""
    from app.engine.spi import SPIEngine

    short = pd.Series([10.0, 20.0], index=pd.date_range("2026-01-01", periods=2, freq="ME"))
    val, cat, meta = SPIEngine.calculate_spi_3(short)
    assert val is None
    assert cat == "Insufficient Data"
    assert "error" in meta

    # 12 months with alternating NaNs -> zero valid 3-month rolling windows
    vals = [10.0 if i % 2 == 0 else np.nan for i in range(12)]
    sparse = pd.Series(vals, index=pd.date_range("2025-01-01", periods=12, freq="ME"))
    val2, cat2, meta2 = SPIEngine.calculate_spi_3(sparse)
    assert val2 is None
    assert cat2 == "Insufficient Data"


def test_drought_engine_counts_only_valid_months_for_spi_and_missing_quality():
    """DroughtEngine must treat <12 non-null months as insufficient even if total span >=12 months."""
    dates = pd.date_range("2025-01-01", "2026-10-28", freq="D")
    rain = [np.nan for _ in dates]
    # Populate only 20 days in Oct 2026 -> 1 valid month inside a 22-month span
    for i in range(-20, 0):
        rain[i] = 0.0
    df_sparse = pd.DataFrame({"date": dates, "rainfall_mm": rain})
    m_info = {
        "id": "mahoba",
        "name": "Mahoba",
        "hindi_name": "महोबा",
        "lat": 25.2953,
        "lng": 79.863,
        "elevation_m": 197.1,
        "river_basin": "Ken & Betwa",
        "region": "Bundelkhand Plateau",
        "is_pilot": True,
    }
    res = DroughtRiskEngine.evaluate(m_info, df_sparse, reference_date="2026-10-28", mode="verified")
    spi_ind = next(i for i in res.indicators if i.indicator_id == "drought_spi_3")
    assert spi_ind.value is None
    assert spi_ind.quality_status == "data_pending"
    assert spi_ind.is_data_available is False


def test_trends_multiyear_windows_and_invalid_range():
    """Trends API supports 365/1825/3650 (1y/5y/10y) monthly windows and rejects unsupported ranges."""
    for range_val, expected_days, min_months in [
        ("365", 365, 12),
        ("1825", 1825, 60),
        ("3650", 3650, 120),
        ("5y", 1825, 60),
        ("10y", 3650, 120),
    ]:
        resp = client.get(
            f"/api/v1/trends/rainfall?location=gorakhpur&range={range_val}&aggregation=daily&mode=verified"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["requested_days"] == expected_days
        assert data["available_days"] == expected_days
        assert data["aggregation"] == "monthly"
        assert len(data["series"]) >= min_months
        assert str(expected_days) in data["observation_window"]

    bad = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=999&mode=verified")
    assert bad.status_code == 400


def test_trends_preserves_missing_month_and_excludes_from_departure(monkeypatch):
    """All-null month remains missing (None) and is excluded from departure baseline sum."""
    import app.api.trends as trends_api

    dates = pd.date_range("2026-08-01", "2026-10-31", freq="D")
    rain = [np.nan if d.month == 9 else 10.0 for d in dates]
    df_gap = pd.DataFrame({"date": dates, "rainfall_mm": rain})
    monkeypatch.setattr(trends_api.ingestion_service, "load_daily_rainfall", lambda *a, **kw: df_gap)

    resp = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=90&aggregation=monthly&mode=verified")
    assert resp.status_code == 200
    data = resp.json()
    sep = next(p for p in data["series"] if p["date"].startswith("Sep "))
    assert sep["observed_rainfall_mm"] is None
    assert sep["is_missing"] is True
    assert sep["data_quality"] == "missing"
    assert data["data_coverage_pct"] < 100.0
    # range=90 over Aug 1..Oct 31 (92 days) slices Aug 3..Oct 31 -> 29/31 days in Aug + full Oct,
    # and excludes missing September (195.1 mm)
    expected_aug_oct = round(273.1 * (29 / 31), 1) + 40.2
    assert data["historical_baseline_avg_mm"] == pytest.approx(expected_aug_oct, abs=0.2)


# ==============================================================================
# INVARIANT 7: Incomplete rainfall windows are never marked complete
# ==============================================================================
def test_flood_engine_sparse_window_suppressed_and_partial():
    """FloodRiskEngine suppresses partial 7d/30d sums and reports partial completeness with exact counts."""
    g_info = {
        "id": "gorakhpur",
        "name": "Gorakhpur",
        "hindi_name": "गोरखपुर",
        "lat": 26.7606,
        "lng": 83.3732,
        "elevation_m": 84.0,
        "river_basin": "Rapti & Rohini",
        "region": "Eastern Terai Plain",
        "is_pilot": True,
    }
    dates = pd.date_range("2026-09-29", "2026-10-28", freq="D")
    # Provide only 3 valid days inside last 7 days (and 20 valid days total out of 30)
    rain = []
    for i, d in enumerate(dates):
        if i < 10:
            rain.append(np.nan)
        elif d >= pd.Timestamp("2026-10-22") and d <= pd.Timestamp("2026-10-25"):
            rain.append(np.nan)
        else:
            rain.append(5.0)
    sparse_df = pd.DataFrame({"date": dates, "rainfall_mm": rain})

    res = FloodRiskEngine.evaluate(g_info, sparse_df, reference_date="2026-10-28", mode="verified")
    ind = {i.indicator_id: i for i in res.indicators}

    assert res.data_completeness == "partial"
    assert res.is_data_available is False
    assert res.risk_level == "pending"

    assert ind["flood_precip_7d_accum"].value is None
    assert ind["flood_precip_7d_accum"].quality_status == "missing"
    assert ind["flood_precip_7d_accum"].is_data_available is False
    assert ind["flood_precip_7d_accum"].observed_days == 3
    assert ind["flood_precip_7d_accum"].expected_days == 7
    assert ind["flood_precip_7d_accum"].coverage_pct == pytest.approx(42.9, abs=0.1)

    assert ind["flood_precip_7d_anomaly"].value is None
    assert ind["flood_precip_7d_anomaly"].quality_status == "missing"

    assert ind["flood_precip_30d_accum"].value is None
    assert ind["flood_precip_30d_accum"].quality_status == "missing"
    assert ind["flood_precip_30d_accum"].is_data_available is False
    assert ind["flood_precip_30d_accum"].observed_days == 16
    assert ind["flood_precip_30d_accum"].expected_days == 30

    assert ind["flood_heavy_rainfall_days"].quality_status == "missing" or ind["flood_heavy_rainfall_days"].value is not None
    assert ind["flood_heavy_rainfall_days"].observed_days == 16
    assert ind["flood_heavy_rainfall_days"].expected_days == 30


def test_flood_engine_complete_zero_window_preserved():
    """30 valid days of 0.0 mm are marked complete with exact 0.0 sums and -100% anomaly."""
    g_info = {
        "id": "gorakhpur",
        "name": "Gorakhpur",
        "hindi_name": "गोरखपुर",
        "lat": 26.7606,
        "lng": 83.3732,
        "elevation_m": 84.0,
        "river_basin": "Rapti & Rohini",
        "region": "Eastern Terai Plain",
        "is_pilot": True,
    }
    dates = pd.date_range("2026-09-29", "2026-10-28", freq="D")
    zero_df = pd.DataFrame({"date": dates, "rainfall_mm": [0.0] * len(dates)})

    res = FloodRiskEngine.evaluate(g_info, zero_df, reference_date="2026-10-28", mode="verified")
    ind = {i.indicator_id: i for i in res.indicators}

    assert res.data_completeness == "complete"
    assert res.is_data_available is True
    assert res.risk_level == "low"
    assert ind["flood_precip_7d_accum"].value == 0.0
    assert ind["flood_precip_7d_accum"].observed_days == 7
    assert ind["flood_precip_7d_accum"].expected_days == 7
    assert ind["flood_precip_7d_accum"].coverage_pct == 100.0
    assert ind["flood_precip_7d_accum"].is_data_available is True
    assert ind["flood_precip_7d_anomaly"].value == -100.0
    assert ind["flood_precip_30d_accum"].value == 0.0
    assert ind["flood_precip_30d_accum"].observed_days == 30
    assert ind["flood_precip_30d_accum"].expected_days == 30
    assert ind["flood_heavy_rainfall_days"].value == 0.0
    assert ind["flood_heavy_rainfall_days"].quality_status == "verified"


def test_drought_engine_tracks_partial_monsoon_and_dry_windows():
    """DroughtRiskEngine marks 110/122 monsoon days and partial 90d/60d windows as provisional/partial."""
    dates = pd.date_range("2025-01-01", "2026-10-28", freq="D")
    rain = [0.0] * len(dates)
    # Remove 12 days in June 2026 (110/122 valid Jun-Sep days) and 5 days in Oct 2026 (85/90 valid)
    for i, d in enumerate(dates):
        if pd.Timestamp("2026-06-01") <= d <= pd.Timestamp("2026-06-12"):
            rain[i] = np.nan
        elif pd.Timestamp("2026-10-20") <= d <= pd.Timestamp("2026-10-24"):
            rain[i] = np.nan
    df = pd.DataFrame({"date": dates, "rainfall_mm": rain})
    m_info = {
        "id": "mahoba",
        "name": "Mahoba",
        "hindi_name": "महोबा",
        "lat": 25.2953,
        "lng": 79.863,
        "elevation_m": 197.1,
        "river_basin": "Ken & Betwa",
        "region": "Bundelkhand Plateau",
        "is_pilot": True,
    }
    res = DroughtRiskEngine.evaluate(m_info, df, reference_date="2026-10-28", mode="verified")
    ind = {i.indicator_id: i for i in res.indicators}

    assert res.data_completeness == "partial"
    assert res.is_data_available is False

    assert ind["drought_precip_90d_accum"].value is None
    assert ind["drought_precip_90d_accum"].observed_days == 85
    assert ind["drought_precip_90d_accum"].expected_days == 90
    assert ind["drought_precip_90d_accum"].quality_status == "missing"

    assert ind["drought_seasonal_deficit"].value == -100.0
    assert ind["drought_seasonal_deficit"].observed_days == 110
    assert ind["drought_seasonal_deficit"].expected_days == 122
    assert ind["drought_seasonal_deficit"].quality_status == "provisional"

    assert ind["drought_consecutive_dry_days"].observed_days == 55
    assert ind["drought_consecutive_dry_days"].expected_days == 60
    assert ind["drought_consecutive_dry_days"].quality_status == "provisional"

    assert ind["drought_dry_day_frequency"].value == 100.0
    assert ind["drought_dry_day_frequency"].observed_days == 85
    assert ind["drought_dry_day_frequency"].expected_days == 90
    assert ind["drought_dry_day_frequency"].quality_status == "provisional"


def test_drought_engine_complete_zero_window_preserved():
    """Continuous 2025-2026 valid 0.0 mm series reports complete drought coverage and preserves zero sums."""
    dates = pd.date_range("2025-01-01", "2026-10-28", freq="D")
    zero_df = pd.DataFrame({"date": dates, "rainfall_mm": [0.0] * len(dates)})
    m_info = {
        "id": "mahoba",
        "name": "Mahoba",
        "hindi_name": "महोबा",
        "lat": 25.2953,
        "lng": 79.863,
        "elevation_m": 197.1,
        "river_basin": "Ken & Betwa",
        "region": "Bundelkhand Plateau",
        "is_pilot": True,
    }
    res = DroughtRiskEngine.evaluate(m_info, zero_df, reference_date="2026-10-28", mode="verified")
    ind = {i.indicator_id: i for i in res.indicators}

    assert res.data_completeness == "complete"
    assert res.is_data_available is True
    assert ind["drought_precip_90d_accum"].value == 0.0
    assert ind["drought_precip_90d_accum"].observed_days == 90
    assert ind["drought_precip_90d_accum"].expected_days == 90
    assert ind["drought_precip_90d_accum"].coverage_pct == 100.0
    assert ind["drought_seasonal_deficit"].observed_days == 122
    assert ind["drought_seasonal_deficit"].expected_days == 122
    assert ind["drought_seasonal_deficit"].quality_status == "verified"
    assert ind["drought_dry_day_frequency"].value == 100.0
    assert ind["drought_dry_day_frequency"].quality_status == "verified"
    assert ind["drought_consecutive_dry_days"].value == 60.0
    assert ind["drought_consecutive_dry_days"].quality_status == "verified"
