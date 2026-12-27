"""
JalRakshak GeoShield — Rainfall Dataset Provider Protocol & Cached Adapter (Phase 1A)
"""

from datetime import date
from typing import List, Optional, Protocol, runtime_checkable

import pandas as pd

from ..pipeline.ingestion import DataIngestionService
from ..schemas.common import DataQualityStatus
from ..schemas.rainfall import RainfallDatasetResult, RainfallRecord


@runtime_checkable
class RainfallDatasetProvider(Protocol):
    """Internal protocol decoupling consumers from CSV, DB, or remote rainfall storage."""

    def get_records(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> RainfallDatasetResult:
        ...

    def get_dataframe(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> pd.DataFrame:
        ...


class CachedRainfallDatasetProvider:
    """Wraps existing DataIngestionService with typed RainfallRecord & coverage metadata."""

    def __init__(self, ingestion_service: Optional[DataIngestionService] = None):
        self._ingestion = ingestion_service or DataIngestionService()

    def get_records(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> RainfallDatasetResult:
        clean_id = district_id.lower().replace("district-", "").strip()
        df = self._ingestion.load_daily_rainfall(
            district_id, start_date=start_date, end_date=end_date, mode=mode
        )
        is_demo = mode == "demo"
        source_id = (
            "open_meteo_forecast"
            if mode == "live"
            else ("local_demo_fixture" if is_demo else "open_meteo_archive")
        )
        default_quality: DataQualityStatus = (
            "provisional"
            if mode == "live"
            else ("simulated_demo" if is_demo else "historical_model_estimate")
        )

        records: List[RainfallRecord] = []
        if not df.empty:
            df_sorted = df.copy()
            df_sorted["date"] = pd.to_datetime(df_sorted["date"])
            df_sorted = df_sorted.sort_values("date")
            for row in df_sorted.to_dict(orient="records"):
                raw_date = row["date"]
                obs_date: date = raw_date.date() if hasattr(raw_date, "date") else date.fromisoformat(str(raw_date)[:10])
                raw_rain = row.get("rainfall_mm")
                rain_val: Optional[float] = None if pd.isna(raw_rain) else float(raw_rain)
                row_source = str(row["data_source"]) if ("data_source" in row and not pd.isna(row["data_source"])) else source_id
                row_res = str(row["spatial_resolution"]) if ("spatial_resolution" in row and not pd.isna(row["spatial_resolution"])) else None
                row_ts = str(row["retrieval_timestamp"]) if ("retrieval_timestamp" in row and not pd.isna(row["retrieval_timestamp"])) else None
                records.append(
                    RainfallRecord(
                        observation_date=obs_date,
                        district_id=clean_id,
                        rainfall_mm=rain_val,
                        data_source=row_source,
                        quality_status="missing" if rain_val is None else default_quality,
                        is_demo_data=is_demo,
                        spatial_resolution=row_res,
                        retrieval_timestamp=row_ts,
                    )
                )

        expected_days: Optional[int] = None
        if start_date and end_date:
            s_dt = date.fromisoformat(start_date[:10])
            e_dt = date.fromisoformat(end_date[:10])
            if e_dt >= s_dt:
                expected_days = (e_dt - s_dt).days + 1
        elif records:
            min_d = min(r.observation_date for r in records)
            max_d = max(r.observation_date for r in records)
            expected_days = (max_d - min_d).days + 1

        return RainfallDatasetResult(
            district_id=clean_id,
            mode=mode,
            source_id=source_id,
            records=records,
            expected_days=expected_days,
            is_demo_data=is_demo,
        )

    def get_dataframe(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> pd.DataFrame:
        return self.get_records(
            district_id, start_date=start_date, end_date=end_date, mode=mode
        ).to_dataframe()
