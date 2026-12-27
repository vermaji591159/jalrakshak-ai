"""
JalRakshak GeoShield — Historical Assessment Replay Service (Zero Future Leakage)

Replays existing FloodIntelligenceService / DroughtIntelligenceService across cached
historical reference dates while explicitly verifying no future observations leak into
any assessment. Strictly separates internal historical replay from independent
ground-truth validation (which remains unavailable without labeled observed events).
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from ..pipeline.ingestion import DataIngestionService
from .drought_intelligence import DroughtIntelligenceService
from .flood_intelligence import FloodIntelligenceService


class ReplayStepResult(BaseModel):
    as_of_date: str
    risk_level: str
    data_completeness: str
    data_mode: str
    primary_driver: Optional[str] = None
    key_indicators: Dict[str, Any] = Field(default_factory=dict)
    latest_observation_used: Optional[str] = None
    future_leakage_detected: bool = False
    validation_notes: List[str] = Field(default_factory=list)


class HistoricalReplayReport(BaseModel):
    location_id: str
    hazard: Literal["flood", "drought"]
    generated_at: str
    replay_mode: Literal["historical_replay"] = "historical_replay"
    data_mode: str
    future_data_leakage_checked: bool = True
    any_future_leakage_detected: bool = False
    independent_validation_available: bool = False
    observed_events_supplied: bool = False
    skill_metrics: Optional[Dict[str, float]] = None
    replays: List[ReplayStepResult] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    validation_boundary_note: str


class HistoricalReplayService:
    """Reuses existing hazard intelligence services with strict date <= as_of checks."""

    def __init__(
        self,
        flood_service: Optional[FloodIntelligenceService] = None,
        drought_service: Optional[DroughtIntelligenceService] = None,
        ingestion_service: Optional[DataIngestionService] = None,
    ):
        self._flood = flood_service or FloodIntelligenceService()
        self._drought = drought_service or DroughtIntelligenceService()
        self._ingestion = ingestion_service or DataIngestionService()

    @staticmethod
    def _validate_iso_date(raw: str) -> str:
        s = raw.strip()
        try:
            dt = datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError(f"Invalid replay date '{raw}' (expected YYYY-MM-DD).") from exc
        return dt.isoformat()

    @staticmethod
    def _extract_latest_obs_date(assessment: Any) -> Optional[str]:
        """Extracts latest ISO date referenced in assessment timestamps or period text."""
        candidates: List[str] = []
        ts_map = getattr(assessment, "data_timestamps", None) or {}
        for val in ts_map.values():
            if isinstance(val, str) and len(val) >= 10:
                piece = val[:10]
                try:
                    datetime.strptime(piece, "%Y-%m-%d")
                    candidates.append(piece)
                except ValueError:
                    continue
        for ind in getattr(assessment, "indicators", None) or []:
            period = getattr(ind, "observation_period", None)
            if isinstance(period, str):
                for tok in period.replace("to", " ").replace("–", " ").replace("—", " ").split():
                    if len(tok) == 10 and tok[4] == "-" and tok[7] == "-":
                        try:
                            datetime.strptime(tok, "%Y-%m-%d")
                            candidates.append(tok)
                        except ValueError:
                            continue
        return max(candidates) if candidates else None

    def _default_dates(self, location: str, hazard: str) -> List[str]:
        info = self._ingestion.get_district_info(location)
        if not info.get("is_pilot", False):
            return ["2024-08-15", "2025-08-15", "2026-10-15"]
        if hazard == "flood":
            return ["2024-07-15", "2024-08-15", "2025-08-15", "2026-10-15"]
        return ["2024-05-15", "2024-10-15", "2025-10-15", "2026-10-15"]

    def replay(
        self,
        location: str,
        hazard: Literal["flood", "drought"] = "flood",
        as_of_dates: Optional[List[str]] = None,
        mode: str = "verified",
    ) -> HistoricalReplayReport:
        clean_id = location.strip().lower().replace("district-", "")
        if hazard not in ("flood", "drought"):
            raise ValueError(f"Unsupported hazard '{hazard}' (expected 'flood' or 'drought').")

        dates_raw = as_of_dates if as_of_dates else self._default_dates(clean_id, hazard)
        if len(dates_raw) > 12:
            raise ValueError("Replay supports at most 12 dates per request.")
        clean_dates = sorted({self._validate_iso_date(d) for d in dates_raw})

        steps: List[ReplayStepResult] = []
        any_leakage = False
        overall_mode = "DATA_PENDING"

        for d in clean_dates:
            if hazard == "flood":
                rep = self._flood.assess(clean_id, mode=mode, reference_date=d)
                ind_map = {i.indicator_id: i.value for i in rep.assessment.indicators}
                key_inds = {
                    "precip_7d_mm": ind_map.get("flood_precip_7d_accum"),
                    "precip_30d_mm": ind_map.get("flood_precip_30d_accum"),
                    "hydrological_inundation_available": rep.hydrological_inundation_available,
                }
                notes = list(rep.validation_notes)
            else:
                rep = self._drought.assess(clean_id, mode=mode, reference_date=d)
                ind_map = {i.indicator_id: i.value for i in rep.assessment.indicators}
                key_inds = {
                    "precip_90d_mm": ind_map.get("drought_precip_90d_accum"),
                    "spi_3": ind_map.get("drought_spi_3"),
                    "agricultural_drought_confirmed": rep.agricultural_drought_confirmed,
                }
                notes = list(rep.validation_notes)

            overall_mode = rep.assessment.data_mode
            latest_obs = self._extract_latest_obs_date(rep.assessment)
            leak = bool(latest_obs is not None and latest_obs > d)
            if leak:
                any_leakage = True
                notes.append(f"LEAKAGE DETECTED: latest observation {latest_obs} exceeds as_of {d}.")

            steps.append(
                ReplayStepResult(
                    as_of_date=d,
                    risk_level=rep.assessment.risk_level,
                    data_completeness=rep.data_completeness,
                    data_mode=rep.assessment.data_mode,
                    primary_driver=rep.assessment.primary_risk_driver,
                    key_indicators=key_inds,
                    latest_observation_used=latest_obs,
                    future_leakage_detected=leak,
                    validation_notes=notes,
                )
            )

        return HistoricalReplayReport(
            location_id=clean_id,
            hazard=hazard,
            generated_at=datetime.now(timezone.utc).isoformat(),
            data_mode=overall_mode,
            future_data_leakage_checked=True,
            any_future_leakage_detected=any_leakage,
            independent_validation_available=False,
            observed_events_supplied=False,
            skill_metrics=None,
            replays=steps,
            limitations=[
                "Historical replay uses cached meteorological series filtered to observation_date <= as_of_date.",
                "Cached point series are static snapshots; live retrospective forecast re-runs and revisions are unavailable.",
                "No labeled observed flood inundation extents or official drought declaration dates are bundled locally.",
                "Accuracy/skill metrics (precision, recall, Brier score, ROC-AUC) are intentionally omitted until independent event labels are supplied.",
            ],
            validation_boundary_note=(
                "HISTORICAL REPLAY ONLY — NOT INDEPENDENT VALIDATION. "
                "This report checks internal engine determinism and zero future-data leakage against cached records; "
                "it does NOT establish predictive accuracy against real-world flood or drought events."
            ),
        )
