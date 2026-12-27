"""
JalRakshak GeoShield — Phase 3 Flood Intelligence Service

Wraps FloodRiskEngine with explicit hydrological/inundation input gap disclosures.
Never fabricates river gauge stages, upstream dam discharges, or inundation depths.
"""

from typing import List, Optional
import pandas as pd

from ..core.clock import resolve_reference_date
from ..engine.flood_engine import FloodRiskEngine
from ..pipeline.ingestion import DataIngestionService
from ..providers.rainfall import CachedRainfallDatasetProvider, RainfallDatasetProvider
from ..schemas.geoshield import FloodIntelligenceReport, InputGap

_FLOOD_MISSING_INPUTS: List[InputGap] = [
    InputGap(
        input_id="river_stage_gauge_m",
        name="CWC River Stage Gauge Telemetry (m)",
        status="unintegrated",
        impact="Actual river water level relative to danger mark cannot be determined.",
    ),
    InputGap(
        input_id="upstream_discharge_m3s",
        name="Upstream Reservoir / Nepal Release Discharge (m³/s)",
        status="unintegrated",
        impact="Transboundary flood pulse timing on Rapti/Rohini cannot be modeled.",
    ),
    InputGap(
        input_id="embankment_status",
        name="Embankment Integrity & Breach Telemetry",
        status="missing",
        impact="Localized embankment breach risk cannot be assessed.",
    ),
    InputGap(
        input_id="inundation_depth_raster",
        name="Validated Hydrodynamic Inundation Depth Raster",
        status="missing",
        impact="Street-level or village-level flood depth and extent are unavailable.",
    ),
]


class FloodIntelligenceService:
    """Produces honest meteorological flood intelligence paired with missing-input disclosures."""

    def __init__(
        self,
        ingestion_service: Optional[DataIngestionService] = None,
        rainfall_provider: Optional[RainfallDatasetProvider] = None,
    ):
        self._ingestion = ingestion_service or DataIngestionService()
        self._provider = rainfall_provider or CachedRainfallDatasetProvider(self._ingestion)

    def assess(
        self,
        location: str,
        mode: str = "verified",
        reference_date: Optional[str] = None,
        assessment_timestamp: Optional[str] = None,
    ) -> FloodIntelligenceReport:
        info = self._ingestion.get_district_info(location)
        if not info.get("is_pilot", False):
            df = pd.DataFrame(columns=["date", "rainfall_mm"])
        else:
            df = self._provider.get_dataframe(location, mode=mode)
        anchor_date = resolve_reference_date(df, reference_date)
        assessment = FloodRiskEngine.evaluate(
            info,
            df,
            reference_date=anchor_date,
            mode=mode,
            assessment_timestamp=assessment_timestamp,
        )
        validation_notes = [
            "Assessment evaluates meteorological precipitation loading and static terrain vulnerability only.",
            "Hydrodynamic inundation depths and river stage warnings are NOT computed.",
        ]
        if assessment.data_completeness != "complete":
            validation_notes.append(
                f"Assessment window completeness is '{assessment.data_completeness}'; incomplete cumulative sums are suppressed."
            )
        return FloodIntelligenceReport(
            location_id=info["id"],
            assessment=assessment,
            data_completeness=assessment.data_completeness,
            meteorological_loading_available=bool(assessment.is_data_available),
            hydrological_inundation_available=False,
            missing_inputs=list(_FLOOD_MISSING_INPUTS),
            validation_notes=validation_notes,
        )
