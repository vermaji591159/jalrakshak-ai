"""
Regression tests for India pilot clock (Asia/Kolkata), dynamic reference-date resolution,
preservation of explicit historical/replay dates, and removal of ghost map timestamps.
"""

from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pandas as pd

from app.core.clock import resolve_reference_date, today_ist_iso
from app.main import app


def test_today_ist_iso_handles_utc_rollover():
    assert today_ist_iso(datetime(2026, 12, 27, 18, 29, tzinfo=timezone.utc)) == "2026-12-27"
    assert today_ist_iso(datetime(2026, 12, 27, 18, 30, tzinfo=timezone.utc)) == "2026-12-28"


def test_resolve_reference_date_preserves_explicit_and_ignores_trailing_nulls():
    df = pd.DataFrame(
        {
            "date": ["2026-10-27", "2026-10-28", "2026-10-29"],
            "rainfall_mm": [5.0, 0.0, None],
        }
    )
    # Explicit historical/replay date is preserved verbatim
    assert resolve_reference_date(df, explicit="2025-08-15") == "2025-08-15"
    # Omitted date resolves to latest valid non-null observation date
    assert resolve_reference_date(df, explicit=None) == "2026-10-28"
    # Empty DataFrame falls back to IST date
    empty = pd.DataFrame(columns=["date", "rainfall_mm"])
    assert (
        resolve_reference_date(empty, now_utc=datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc))
        == "2026-12-28"
    )


def test_api_default_reference_date_and_map_source_timestamps():
    client = TestClient(app)

    flood_resp = client.get("/api/v1/risk/flood?location=gorakhpur&mode=verified")
    assert flood_resp.status_code == 200
    assert flood_resp.json()["is_data_available"] is True

    gs_flood = client.get("/api/v1/geoshield/flood/gorakhpur?mode=verified")
    assert gs_flood.status_code == 200
    assert gs_flood.json()["meteorological_loading_available"] is True

    # Historical replay explicit date stays respected
    hist_resp = client.get("/api/v1/risk/flood?location=gorakhpur&mode=verified&reference_date=2024-08-15")
    assert hist_resp.status_code == 200
    ind_7d = next(i for i in hist_resp.json()["indicators"] if i["indicator_id"] == "flood_precip_7d_accum")
    assert "2024-08-15" in ind_7d["calculation_window"]

    # Map layers must NOT emit hardcoded "28 Oct 2026, 10:30 AM" default source_timestamp
    map_resp = client.get("/api/v1/map/layers?layer=flood&mode=verified")
    assert map_resp.status_code == 200
    by_id = {d["district_id"]: d for d in map_resp.json()["districts"]}
    assert by_id["gorakhpur"]["source_timestamp"] == "2026-10-28"
    assert by_id["lucknow"]["source_timestamp"] == "Unavailable"
