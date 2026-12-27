"""
JalRakshak GeoShield — Concrete Precipitation Repository (Phase 1B)
"""

from datetime import date
from typing import List, Optional

from sqlalchemy.orm import Session

from ..db.models.precipitation import DailyPrecipitation
from ..providers.rainfall import CachedRainfallDatasetProvider, RainfallDatasetProvider
from ..schemas.rainfall import RainfallDatasetResult, RainfallRecord


class DefaultPrecipitationRepository:
    """
    Reads DailyPrecipitation rows from SQLAlchemy when a session is supplied and populated;
    otherwise delegates transparently to the configured RainfallDatasetProvider.
    """

    def __init__(
        self,
        db: Optional[Session] = None,
        provider: Optional[RainfallDatasetProvider] = None,
    ):
        self._db = db
        self._provider = provider or CachedRainfallDatasetProvider()

    def get_daily_series(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> RainfallDatasetResult:
        clean_id = district_id.lower().replace("district-", "").strip()
        region_id = f"district-{clean_id}"

        if self._db is not None and mode == "verified":
            query = self._db.query(DailyPrecipitation).filter(
                DailyPrecipitation.region_id == region_id
            )
            if start_date:
                query = query.filter(
                    DailyPrecipitation.observation_date >= date.fromisoformat(start_date[:10])
                )
            if end_date:
                query = query.filter(
                    DailyPrecipitation.observation_date <= date.fromisoformat(end_date[:10])
                )
            rows = query.order_by(DailyPrecipitation.observation_date.asc()).all()
            if rows:
                records: List[RainfallRecord] = [
                    RainfallRecord(
                        observation_date=r.observation_date,
                        district_id=clean_id,
                        rainfall_mm=r.rainfall_mm,
                        data_source=r.data_source,
                        quality_status="missing" if r.rainfall_mm is None else "verified",
                        is_demo_data=False,
                    )
                    for r in rows
                ]
                expected_days = None
                if start_date and end_date:
                    s_dt = date.fromisoformat(start_date[:10])
                    e_dt = date.fromisoformat(end_date[:10])
                    if e_dt >= s_dt:
                        expected_days = (e_dt - s_dt).days + 1
                else:
                    expected_days = (records[-1].observation_date - records[0].observation_date).days + 1
                return RainfallDatasetResult(
                    district_id=clean_id,
                    mode=mode,
                    source_id="database_daily_precipitation",
                    records=records,
                    expected_days=expected_days,
                    is_demo_data=False,
                )

        return self._provider.get_records(
            district_id=clean_id,
            start_date=start_date,
            end_date=end_date,
            mode=mode,
        )
