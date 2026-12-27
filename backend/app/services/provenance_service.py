"""
JalRakshak GeoShield — Phase 2 Environmental Data Infrastructure & Provenance Service

Computes actual file-level metadata (existence, size, SHA-256 prefix, row count,
null count, date extent, and freshness age) strictly from files present on disk.
"""

import csv
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from typing import List, Optional

from ..core.provenance import get_all_sources
from ..core.settings import AppSettings, get_settings
from ..schemas.geoshield import DatasetArtifactAudit, ProvenanceAuditReport


class ProvenanceService:
    """Audits local precipitation datasets and registered source definitions."""

    def __init__(self, settings: Optional[AppSettings] = None):
        self._settings = settings or get_settings()

    @staticmethod
    def _audit_csv_file(
        path: Path,
        data_role: str,
        attribution_note: str,
        staleness_threshold_hours: float,
        now_utc: datetime,
    ) -> DatasetArtifactAudit:
        district_id = path.stem.split("_")[0] if "_" in path.stem else None
        if not path.exists():
            return DatasetArtifactAudit(
                filename=path.name,
                district_id=district_id,
                data_role=data_role,
                exists=False,
                is_stale=True,
                attribution_note=attribution_note,
            )

        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        row_count = 0
        missing_count = 0
        date_min: Optional[str] = None
        date_max: Optional[str] = None

        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                row_count += 1
                raw_date = (row.get("date") or "").strip()[:10]
                if raw_date:
                    if date_min is None or raw_date < date_min:
                        date_min = raw_date
                    if date_max is None or raw_date > date_max:
                        date_max = raw_date
                raw_rain = row.get("rainfall_mm")
                if raw_rain is None or str(raw_rain).strip() == "":
                    missing_count += 1
                else:
                    try:
                        float(raw_rain)
                    except ValueError:
                        missing_count += 1

        age_hours: Optional[float] = None
        is_stale = True
        if date_max:
            try:
                latest_dt = datetime.strptime(date_max, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                age_hours = round(max(0.0, (now_utc - latest_dt).total_seconds() / 3600.0), 1)
                is_stale = age_hours > staleness_threshold_hours
            except ValueError:
                pass

        return DatasetArtifactAudit(
            filename=path.name,
            district_id=district_id,
            data_role=data_role,
            exists=True,
            size_bytes=path.stat().st_size,
            sha256_prefix=digest,
            row_count=row_count,
            missing_rainfall_count=missing_count,
            date_start=date_min,
            date_end=date_max,
            data_age_hours=age_hours,
            is_stale=is_stale,
            attribution_note=attribution_note,
        )

    def build_audit_report(self) -> ProvenanceAuditReport:
        now_utc = datetime.now(timezone.utc)
        data_dir = self._settings.data_dir
        threshold = self._settings.data_staleness_hours

        datasets: List[DatasetArtifactAudit] = []
        for path in sorted(data_dir.glob("*_chirps_daily*.csv")):
            is_verified_file = path.name.endswith("_verified.csv")
            role = "cached_point_series" if is_verified_file else "demo_fixture"
            note = (
                "Cached representative-point series (attributed to Open-Meteo archive in prior audit; "
                "independent lineage verification against raw CHIRPS remains required)."
                if is_verified_file
                else "Synthetic local demonstration fixture generated for prototype verification."
            )
            datasets.append(
                self._audit_csv_file(
                    path=path,
                    data_role=role,
                    attribution_note=note,
                    staleness_threshold_hours=threshold,
                    now_utc=now_utc,
                )
            )

        sources = get_all_sources()
        source_ids = [s.get("source_id") or s.get("id", "") for s in sources]

        return ProvenanceAuditReport(
            generated_at=now_utc.isoformat(),
            staleness_threshold_hours=threshold,
            datasets=datasets,
            registered_sources_count=len(sources),
            source_ids=source_ids,
            live_data_enabled=self._settings.live_data_enabled,
            limitations=[
                "Date extents reflect observation days in local CSVs, not live retrieval timestamps.",
                "CHIRPS and GPM entries in the source registry are reference products; raw satellite rasters are not bundled locally.",
                "No authenticated live government alert API (IMD/UPSDMA/CWC) is connected.",
            ],
        )
