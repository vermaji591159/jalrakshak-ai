"""
JalRakshak GeoShield — Typed Rainfall Record & Dataset Models (Phase 1A)

Enforces strict missing-vs-zero semantics:
- None / NaN / Inf rainfall values are preserved as None (is_missing=True, quality_status="missing").
- Legitimate 0.0 mm observations are preserved as 0.0 (is_zero_measured=True, is_missing=False).
- Negative rainfall values are rejected explicitly.
"""

from datetime import date, datetime, timezone
import math
from typing import List, Optional

import pandas as pd
from pydantic import BaseModel, Field, field_validator, model_validator

from .common import DataQualityStatus


class RainfallRecord(BaseModel):
    """Canonical daily precipitation observation or estimate record."""

    observation_date: date
    district_id: str = Field(..., min_length=1)
    rainfall_mm: Optional[float] = None
    data_source: str = "unknown"
    quality_status: DataQualityStatus = "verified"
    is_missing: bool = False
    is_zero_measured: bool = False
    is_demo_data: bool = False
    spatial_resolution: Optional[str] = None
    retrieval_timestamp: Optional[str] = None

    @field_validator("district_id")
    @classmethod
    def normalize_district_id(cls, value: str) -> str:
        clean = value.strip().lower().replace("district-", "")
        if not clean:
            raise ValueError("district_id cannot be empty")
        return clean

    @field_validator("rainfall_mm", mode="before")
    @classmethod
    def coerce_non_finite_to_none_and_validate_non_negative(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and value.strip() == "":
            return None
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid rainfall_mm value: {value!r}")
        if math.isnan(numeric) or math.isinf(numeric):
            return None
        if numeric < 0.0:
            raise ValueError(f"Negative rainfall_mm is physically invalid: {numeric}")
        return numeric

    @model_validator(mode="after")
    def align_missing_and_zero_flags(self):
        if self.rainfall_mm is None:
            self.is_missing = True
            self.is_zero_measured = False
            self.quality_status = "missing"
        else:
            self.is_missing = False
            self.is_zero_measured = self.rainfall_mm == 0.0
            if self.quality_status == "missing":
                self.quality_status = "verified"
        return self


class RainfallDatasetResult(BaseModel):
    """Structured dataset returned by any RainfallDatasetProvider implementation."""

    district_id: str
    mode: str
    source_id: str
    records: List[RainfallRecord] = Field(default_factory=list)
    expected_days: Optional[int] = None
    observed_days: int = 0
    missing_days: int = 0
    coverage_pct: float = 0.0
    is_demo_data: bool = False
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @model_validator(mode="after")
    def compute_coverage_summary(self):
        observed_dates = {r.observation_date for r in self.records if r.rainfall_mm is not None}
        missing_dates = {r.observation_date for r in self.records if r.rainfall_mm is None} - observed_dates
        self.observed_days = len(observed_dates)
        self.missing_days = len(missing_dates)
        denom = self.expected_days if (self.expected_days and self.expected_days > 0) else (self.observed_days + self.missing_days)
        self.coverage_pct = round((self.observed_days / denom) * 100.0, 1) if denom > 0 else 0.0
        return self

    def to_dataframe(self) -> pd.DataFrame:
        """Converts typed records back into the legacy pandas DataFrame contract."""
        if not self.records:
            return pd.DataFrame(columns=["date", "rainfall_mm"])
        rows = [
            {
                "date": pd.Timestamp(r.observation_date),
                "rainfall_mm": r.rainfall_mm,
                "data_source": r.data_source,
                "quality_status": r.quality_status,
                "is_demo_data": r.is_demo_data,
                "spatial_resolution": r.spatial_resolution,
            }
            for r in self.records
        ]
        return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
