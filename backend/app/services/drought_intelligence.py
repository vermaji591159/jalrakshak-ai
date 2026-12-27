"""
JalRakshak GeoShield — Phase 4 Drought Intelligence Service

Wraps DroughtRiskEngine with explicit soil-moisture/groundwater/agronomy input gap disclosures.
Never fabricates crop losses, groundwater depletion depths, or soil moisture readings.
"""

from typing import List, Optional
import pandas as pd

from ..core.clock import resolve_reference_date
from ..engine.drought_engine import DroughtRiskEngine
from ..pipeline.ingestion import DataIngestionService
from ..providers.rainfall import CachedRainfallDatasetProvider, RainfallDatasetProvider
from ..schemas.geoshield import DroughtIntelligenceReport, InputGap

_DROUGHT_MISSING_INPUTS: List[InputGap] = [
    InputGap(
        input_id="root_zone_soil_moisture",
        name="In-Situ / Satellite Root-Zone Soil Moisture",
        status="missing",
        impact="Agricultural drought onset cannot be confirmed from rainfall deficit alone.",
    ),
    InputGap(
        input_id="groundwater_piezometer_levels",
        name="CGWB Piezometer & Aquifer Depth Telemetry",
        status="missing",
        impact="Hard-rock Bundelkhand groundwater stress is not measured.",
    ),
    InputGap(
        input_id="crop_cutting_survey",
        name="District Crop-Cutting & Yield Survey Data",
        status="manual_only",
        impact="Economic crop loss and official drought gazette triggers remain external.",
    ),
    InputGap(
        input_id="reservoir_storage_pct",
        name="Local Reservoir & Minor Irrigation Storage (%)",
        status="missing",
        impact="Drinking water and canal irrigation buffer capacity are unmeasured.",
    ),
]


class DroughtIntelligenceService:
    """Produces honest meteorological drought intelligence paired with missing-input disclosures."""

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
    ) -> DroughtIntelligenceReport:
        info = self._ingestion.get_district_info(location)
        if not info.get("is_pilot", False):
            df = pd.DataFrame(columns=["date", "rainfall_mm"])
        else:
            df = self._provider.get_dataframe(location, mode=mode)
        anchor_date = resolve_reference_date(df, reference_date)
        assessment = DroughtRiskEngine.evaluate(
            info,
            df,
            reference_date=anchor_date,
            mode=mode,
            assessment_timestamp=assessment_timestamp,
        )
        validation_notes = [
            "Assessment evaluates meteorological precipitation deficit and SPI-3 only.",
            "Agricultural drought declaration requires field crop surveys and ground telemetry outside this system.",
        ]
        if assessment.data_completeness != "complete":
            validation_notes.append(
                f"Assessment window completeness is '{assessment.data_completeness}'; incomplete 90-day sums are suppressed."
            )
        return DroughtIntelligenceReport(
            location_id=info["id"],
            assessment=assessment,
            data_completeness=assessment.data_completeness,
            meteorological_deficit_available=bool(assessment.is_data_available),
            agricultural_drought_confirmed=False,
            missing_inputs=list(_DROUGHT_MISSING_INPUTS),
            validation_notes=validation_notes,
        )
