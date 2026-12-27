from fastapi.testclient import TestClient
from app.main import app
from app.schemas.assistant import GroundedEvidenceItem

client = TestClient(app)


def test_verified_map_uses_assessment_not_fixture():
    features = {d["district_id"]: d for d in client.get("/api/v1/map/layers?mode=verified").json()["districts"]}
    flood = client.get("/api/v1/risk/flood?location=gorakhpur&mode=verified").json()
    drought = client.get("/api/v1/risk/drought?location=mahoba&mode=verified").json()
    assert features["gorakhpur"]["flood_risk"] == flood["risk_level"]
    assert features["mahoba"]["drought_risk"] == drought["risk_level"]
    assert features["gorakhpur"]["rainfall_anomaly_pct"] == next(
        i["value"] for i in flood["indicators"] if i["indicator_id"] == "flood_precip_7d_anomaly"
    )
    assert features["lucknow"]["is_data_available"] is False
    assert features["lucknow"]["rainfall_anomaly_pct"] is None


def test_dashboard_alerts_are_scoped_to_location():
    pending = client.get("/api/v1/dashboard?location=lucknow&mode=verified").json()
    assert pending["recent_alerts"] == []
    assert all(card["value"] is None for card in pending["metric_cards"])
    selected = client.get("/api/v1/dashboard?location=mahoba&mode=verified").json()
    assert all(alert["location"] == "Mahoba" for alert in selected["recent_alerts"])


def test_assistant_evidence_preserves_missing_value():
    evidence = GroundedEvidenceItem(
        indicator_id="test", name="Rainfall", value=None, units="mm",
        category="derived_indicator", observation_period="90 days", quality_status="missing",
    )
    assert evidence.value is None


def test_trends_range_normalization_and_chronological_months():
    res_7d = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=7d&aggregation=daily&mode=verified")
    assert res_7d.status_code == 200
    assert res_7d.json()["time_period"] == "7 days"
    assert len(res_7d.json()["series"]) == 7

    res_90d = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=90d&aggregation=daily&mode=verified")
    assert res_90d.status_code == 200
    assert res_90d.json()["time_period"] == "90 days"
    assert len(res_90d.json()["series"]) == 90

    res_365 = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=365&aggregation=monthly&mode=verified")
    assert res_365.status_code == 200
    series = res_365.json()["series"]
    # 365-day span covering Oct 2025 -> Oct 2026 must yield distinct year-month buckets (no collapsed Oct)
    labels = [pt["date"] for pt in series]
    assert len(labels) == len(set(labels))
    assert any("2025" in lbl for lbl in labels)
    assert any("2026" in lbl for lbl in labels)
    # Single-source-of-truth climatology: July normal for Gorakhpur is 345.3 mm (not legacy 290)
    july_pts = [pt for pt in series if pt["date"].startswith("Jul ")]
    assert july_pts and july_pts[0]["historical_avg_mm"] == 345.3


def test_trends_demo_mode_does_not_claim_open_meteo_archive():
    res_demo = client.get("/api/v1/trends/rainfall?location=gorakhpur&range=30&aggregation=daily&mode=demo")
    assert res_demo.status_code == 200
    sources = res_demo.json()["sources"]
    assert all("open-meteo" not in s.lower() for s in sources)


def test_map_layers_live_mode_and_observation_date():
    live_res = client.get("/api/v1/map/layers?layer=flood&mode=live")
    assert live_res.status_code == 200
    assert live_res.json()["data_mode"] == "LIVE_MODEL"

    verified_res = client.get("/api/v1/map/layers?layer=flood&mode=verified")
    assert verified_res.status_code == 200
    districts = {d["district_id"]: d for d in verified_res.json()["districts"]}
    assert districts["gorakhpur"]["last_updated"] == "2026-10-28"
    assert districts["lucknow"]["last_updated"] == "Unavailable"


def test_engines_preserve_is_pilot_and_exclude_future_rows():
    import pandas as pd
    from app.engine.flood_engine import FloodRiskEngine
    from app.engine.drought_engine import DroughtRiskEngine
    from app.pipeline.ingestion import DataIngestionService

    ingestion = DataIngestionService()
    g_info = ingestion.get_district_info("gorakhpur")
    m_info = ingestion.get_district_info("mahoba")
    empty_df = pd.DataFrame(columns=["date", "rainfall_mm"])

    g_empty = FloodRiskEngine.evaluate(g_info, empty_df, reference_date="2026-10-28", mode="verified")
    m_empty = DroughtRiskEngine.evaluate(m_info, empty_df, reference_date="2026-10-28", mode="verified")
    assert g_empty.location.is_pilot is True
    assert m_empty.location.is_pilot is True

    # Rows dated after reference_date must NOT affect heavy_rainfall_days or dry_spell_days
    dates = pd.date_range("2026-08-01", "2026-11-10", freq="D")
    rain = [0.0 if d <= pd.Timestamp("2026-10-28") else 100.0 for d in dates]
    future_df = pd.DataFrame({"date": dates, "rainfall_mm": rain})

    flood_eval = FloodRiskEngine.evaluate(g_info, future_df, reference_date="2026-10-28", mode="verified")
    heavy_days = next(i.value for i in flood_eval.indicators if i.indicator_id == "flood_heavy_rainfall_days")
    assert heavy_days == 0.0

    # 30-day inclusive window check: 2026-09-29..2026-10-28 = 30 days; 2026-09-28 is day 31 (excluded)
    rain_edge = [100.0 if d == pd.Timestamp("2026-09-28") else 0.0 for d in dates]
    edge_df = pd.DataFrame({"date": dates, "rainfall_mm": rain_edge})
    flood_edge = FloodRiskEngine.evaluate(g_info, edge_df, reference_date="2026-10-28", mode="verified")
    heavy_edge = next(i.value for i in flood_edge.indicators if i.indicator_id == "flood_heavy_rainfall_days")
    assert heavy_edge == 0.0

    # Drought dry_day_frequency: 90-day inclusive window excludes day 91 (2026-07-30)
    d_dates = pd.date_range("2026-07-30", "2026-10-28", freq="D")
    d_rain = [50.0 if d == pd.Timestamp("2026-07-30") else 0.0 for d in d_dates]
    d_edge_df = pd.DataFrame({"date": d_dates, "rainfall_mm": d_rain})
    drought_edge = DroughtRiskEngine.evaluate(m_info, d_edge_df, reference_date="2026-10-28", mode="verified")
    dry_freq = next(i.value for i in drought_edge.indicators if i.indicator_id == "drought_dry_day_frequency")
    assert dry_freq == 100.0


def test_assistant_live_mode_reports_live_model():
    from app.engine.assistant_engine import GroundedAssistantEngine

    evidence = GroundedAssistantEngine.retrieve_grounded_evidence("gorakhpur", "rainfall", mode="live")
    assert evidence["data_mode"] == "LIVE_MODEL"
