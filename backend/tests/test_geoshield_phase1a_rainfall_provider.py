"""
JalRakshak GeoShield Phase 1A — RainfallRecord & RainfallDatasetProvider tests.
"""

from datetime import date
import math
import pandas as pd
import pytest
from pydantic import ValidationError

from app.providers.rainfall import CachedRainfallDatasetProvider, RainfallDatasetProvider
from app.schemas.rainfall import RainfallDatasetResult, RainfallRecord


def test_rainfall_record_missing_and_non_finite_semantics():
    rec_none = RainfallRecord(
        observation_date=date(2026, 10, 1),
        district_id="district-Gorakhpur",
        rainfall_mm=None,
        data_source="test",
    )
    assert rec_none.district_id == "gorakhpur"
    assert rec_none.rainfall_mm is None
    assert rec_none.is_missing is True
    assert rec_none.is_zero_measured is False
    assert rec_none.quality_status == "missing"

    rec_nan = RainfallRecord(
        observation_date=date(2026, 10, 2),
        district_id="mahoba",
        rainfall_mm=float("nan"),
        data_source="test",
    )
    assert rec_nan.rainfall_mm is None
    assert rec_nan.is_missing is True
    assert rec_nan.quality_status == "missing"


def test_rainfall_record_zero_and_positive_and_negative_rejection():
    rec_zero = RainfallRecord(
        observation_date=date(2026, 10, 3),
        district_id="mahoba",
        rainfall_mm=0.0,
        data_source="test",
        quality_status="missing",  # aligned away when numeric measurement exists
    )
    assert rec_zero.rainfall_mm == 0.0
    assert rec_zero.is_zero_measured is True
    assert rec_zero.is_missing is False
    assert rec_zero.quality_status == "verified"

    with pytest.raises(ValidationError):
        RainfallRecord(
            observation_date=date(2026, 10, 4),
            district_id="gorakhpur",
            rainfall_mm=-2.5,
            data_source="test",
        )


def test_cached_provider_conforms_to_protocol_and_preserves_complete_zero_missing():
    class StubIngestion:
        def load_daily_rainfall(self, district_id, start_date=None, end_date=None, mode="verified"):
            return pd.DataFrame({
                "date": pd.to_datetime(["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04"]),
                "rainfall_mm": [0.0, None, 15.5, math.nan],
            })

    provider = CachedRainfallDatasetProvider(ingestion_service=StubIngestion())
    assert isinstance(provider, RainfallDatasetProvider)

    result: RainfallDatasetResult = provider.get_records(
        "gorakhpur", start_date="2026-10-01", end_date="2026-10-05", mode="verified"
    )
    assert result.observed_days == 2
    assert result.missing_days == 2
    assert result.expected_days == 5
    assert result.coverage_pct == 40.0
    assert result.records[0].is_zero_measured is True
    assert result.records[1].is_missing is True
    assert result.records[2].rainfall_mm == 15.5
    assert result.records[3].is_missing is True

    df = result.to_dataframe()
    assert df.loc[0, "rainfall_mm"] == 0.0
    assert pd.isna(df.loc[1, "rainfall_mm"])
    assert df.loc[2, "rainfall_mm"] == 15.5
    assert pd.isna(df.loc[3, "rainfall_mm"])


def test_cached_provider_loads_complete_pilot_dataset():
    provider = CachedRainfallDatasetProvider()
    result = provider.get_records(
        "gorakhpur", start_date="2026-10-22", end_date="2026-10-28", mode="verified"
    )
    assert result.source_id == "open_meteo_archive"
    assert result.expected_days == 7
    assert result.observed_days == 7
    assert result.missing_days == 0
    assert result.coverage_pct == 100.0
