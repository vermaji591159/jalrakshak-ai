"""
JalRakshak GeoShield — Additive Foundation Endpoints (Phases 1A–9)

Provides read-only status/audit/intelligence/foundation endpoints and local-draft-only
communications without modifying any legacy /api/v1/* contracts.
"""

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query

from ..core.settings import get_settings
from ..pipeline.spatial_aggregation import SpatialAggregationError
from ..pipeline.validation import DataValidationError
from ..providers.ai import get_ai_provider
from ..providers.geospatial import (
    ElevationSummary,
    LocalBenchmarkElevationProvider,
    LocalGeoJSONMapLayerProvider,
    MODISNDVISatelliteProvider,
    SatelliteImageryStatus,
    ScientificStorageAdapter,
    UnavailableSatelliteDataProvider,
)
from ..providers.notifications import OutboxRecord, get_notification_provider
from ..providers.translation import TranslationResult, get_translation_provider
from ..schemas.geoshield import (
    CommunicationDraft,
    CommunicationDraftRequest,
    DroughtIntelligenceReport,
    EvacuationPlanResult,
    FloodIntelligenceReport,
    GeoShieldStatusResponse,
    GISCatalogReport,
    HumanImpactAssessment,
    OutboxReviewRequest,
    PhaseReadinessItem,
    ProvenanceAuditReport,
    ProviderCapabilitiesResponse,
    ProviderCapabilityItem,
    TranslateDraftRequest,
)
from ..services.communication_service import CommunicationDraftService
from ..services.drought_intelligence import DroughtIntelligenceService
from ..services.evacuation_service import EvacuationPlanningService
from ..services.flood_intelligence import FloodIntelligenceService
from ..services.gis_service import GISCatalogService
from ..services.human_impact_service import HumanImpactService
from ..services.official_alerts import OfficialAlertsFeedResponse, fetch_official_alerts
from ..services.provenance_service import ProvenanceService
from ..services.replay_service import HistoricalReplayReport, HistoricalReplayService
from ..services.real_environment_data import (
    PopulationEstimate,
    RiverDischargeEstimate,
    SoilMoisture,
    population_estimate,
    river_discharge,
    soil_moisture,
)

router = APIRouter(prefix="/geoshield", tags=["GeoShield Foundations"])

_provenance = ProvenanceService()
_flood = FloodIntelligenceService()
_drought = DroughtIntelligenceService()
_gis = GISCatalogService()
_impact = HumanImpactService()
_evacuation = EvacuationPlanningService()
_translation = get_translation_provider()
_notifications = get_notification_provider()
_map_provider = LocalGeoJSONMapLayerProvider(service=_gis)
_elevation_provider = LocalBenchmarkElevationProvider()
_satellite_provider = UnavailableSatelliteDataProvider()
_modis_provider = MODISNDVISatelliteProvider()
_storage_provider = ScientificStorageAdapter()
_replay = HistoricalReplayService(flood_service=_flood, drought_service=_drought)
_comms = CommunicationDraftService(
    flood_service=_flood,
    drought_service=_drought,
    translation_provider=_translation,
    notification_provider=_notifications,
)


@router.get("/status", response_model=GeoShieldStatusResponse)
def get_geoshield_status() -> GeoShieldStatusResponse:
    settings = get_settings()
    return GeoShieldStatusResponse(
        generated_at=datetime.now(timezone.utc).isoformat(),
        external_dispatch_enabled=settings.external_dispatch_enabled,
        phases=[
            PhaseReadinessItem(phase="1A", title="RainfallRecord & RainfallDatasetProvider", status="completed", notes="Pydantic record, CachedRainfallDatasetProvider protocol adapter, and trends consumer migrated."),
            PhaseReadinessItem(phase="1B", title="Repositories, AI Separation, Settings & Docker Portability", status="completed", notes="Region/Precipitation repositories, optional AIExplanationProvider, AppSettings, and docker-compose alignment."),
            PhaseReadinessItem(phase="2", title="Environmental Data Infrastructure & Provenance", status="completed", notes="On-disk SHA-256, row/null counts, observation extent, and staleness audit service."),
            PhaseReadinessItem(phase="3", title="Flood Intelligence Foundation", status="foundation_only", notes="Meteorological loading + window completeness ready. Optional GloFAS v4 modeled river discharge connector available (non-official); CWC river gauges and validated inundation rasters remain missing."),
            PhaseReadinessItem(phase="4", title="Drought Intelligence Foundation", status="foundation_only", notes="Meteorological deficit and SPI-3 ready. Separate representative-point Open-Meteo soil moisture model and ORNL DAAC MODIS MOD13Q1 16-day NDVI connectors available (non-official, quality-gated); ground validation, piezometers, and crop surveys remain missing."),
            PhaseReadinessItem(phase="5", title="GIS Layer Inventory", status="foundation_only", notes="Pilot GeoJSON boundaries, WorldPop modeled population GeoJSON, informational ODbL OpenStreetMap roads & facilities, and optional user-supplied EPSG:4326 dem.tif raster elevation/slope support ready; raw SRTM GeoTIFF, validated flood polygons, verified road routing graph, and non-pilot polygons remain missing."),
            PhaseReadinessItem(phase="6", title="Human Impact Assessment", status="blocked_by_data", notes="WorldPop R2024B modeled population is connected for pilot districts; community-mapped OSM layers are kept strictly informational (verified=false) and excluded from exposure totals. Independently validated time-appropriate hazard footprints and verified exposure layers remain required."),
            PhaseReadinessItem(phase="7", title="Evacuation Planning", status="blocked_by_data", notes="Local non-operational road/shelter connectors implemented with explicit origin and snap-limit guards; community-mapped OSM facilities/roads are NOT treated as official shelters or passable routes. Official relief shelter registries, verified routing graphs, and live closures remain unavailable."),
            PhaseReadinessItem(phase="8", title="AI-Assisted Communications (Local Drafts & Simulated Outbox)", status="completed", notes="Human-reviewed EN/HI drafts, TranslationProvider local glossary fallback, accessible browser speech playback, and local simulated notification outbox (draft -> approved/rejected -> simulated_delivered). External dispatch permanently disabled."),
            PhaseReadinessItem(phase="9", title="Validation, Performance & Portability Docs", status="completed", notes="Additive endpoints tested offline with zero external/paid calls; report recorded."),
        ],
    )


@router.get("/provenance", response_model=ProvenanceAuditReport)
def get_provenance_audit() -> ProvenanceAuditReport:
    return _provenance.build_audit_report()


@router.get("/flood/{location}", response_model=FloodIntelligenceReport)
def get_flood_intelligence(
    location: str,
    mode: str = Query("verified"),
    reference_date: Optional[str] = Query(None, description="Optional anchor date (YYYY-MM-DD); defaults to latest valid observation date."),
) -> FloodIntelligenceReport:
    try:
        return _flood.assess(location, mode=mode, reference_date=reference_date)
    except (DataValidationError, SpatialAggregationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/drought/{location}", response_model=DroughtIntelligenceReport)
def get_drought_intelligence(
    location: str,
    mode: str = Query("verified"),
    reference_date: Optional[str] = Query(None, description="Optional anchor date (YYYY-MM-DD); defaults to latest valid observation date."),
) -> DroughtIntelligenceReport:
    try:
        return _drought.assess(location, mode=mode, reference_date=reference_date)
    except (DataValidationError, SpatialAggregationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/providers", response_model=ProviderCapabilitiesResponse)
def get_provider_capabilities() -> ProviderCapabilitiesResponse:
    """Reports active provider-independent domain interfaces and exact external dependencies."""
    settings = get_settings()
    ai_prov = get_ai_provider(settings)
    has_ai_key = bool(settings.gemini_api_key)
    return ProviderCapabilitiesResponse(
        generated_at=datetime.now(timezone.utc).isoformat(),
        external_dispatch_enabled=False,
        paid_services_enabled=False,
        providers=[
            ProviderCapabilityItem(
                domain="rainfall",
                protocol="RainfallDatasetProvider",
                provider_name="CachedRainfallDatasetProvider",
                status="local_ready",
                notes="Reads cached pilot daily CHIRPS CSVs with strict missing-value & window-completeness tracking.",
                external_dependency="Live authenticated IMD/CHIRPS daily ingestion not bundled locally.",
            ),
            ProviderCapabilityItem(
                domain="ai_explanation",
                protocol="AIExplanationProvider",
                provider_name=ai_prov.provider_name,
                status="fallback_local" if not has_ai_key else "local_ready",
                is_external_enabled=has_ai_key,
                notes="Deterministic grounded synthesis by default; optional Google Gemma adapter only when GEMINI_API_KEY is explicitly configured.",
                external_dependency=None if has_ai_key else "Optional GEMINI_API_KEY (not configured).",
            ),
            ProviderCapabilityItem(
                domain="translation",
                protocol="TranslationProvider",
                provider_name=_translation.provider_name,
                status="fallback_local",
                notes="Offline deterministic EN↔HI glossary/template fallback (uncertified; requires human bilingual review).",
                external_dependency="Optional certified human translation or licensed translation service.",
            ),
            ProviderCapabilityItem(
                domain="notifications",
                protocol="NotificationProvider",
                provider_name=_notifications.provider_name,
                status="simulated_local",
                is_simulated=True,
                notes="Local JSON outbox tracking draft -> approved/rejected -> simulated_delivered. Never dispatches real SMS/WhatsApp/email/push.",
                external_dependency="Official DM/UPSDMA alerting gateway authorization (disabled by design).",
            ),
            ProviderCapabilityItem(
                domain="map_layers",
                protocol="MapLayerProvider",
                provider_name=_map_provider.provider_name,
                status="local_ready",
                notes="Wraps GISCatalogService over pilot GeoJSON boundaries, WorldPop R2024B, and informational ODbL OSM roads/facilities.",
                external_dependency="Authoritative verified routing graph, flood polygons, and non-pilot district boundaries.",
            ),
            ProviderCapabilityItem(
                domain="elevation",
                protocol="ElevationDataProvider",
                provider_name=_elevation_provider.provider_name,
                status="benchmark_only",
                notes="Reads optional user-supplied EPSG:4326 dem.tif (rasterio if installed, else stdlib+numpy uncompressed GeoTIFF) for elevation & slope; falls back to static benchmark when absent. Flow accumulation & TWI uncalculated.",
                external_dependency="User-supplied raw SRTM 30m or Copernicus DEM GeoTIFF raster.",
            ),
            ProviderCapabilityItem(
                domain="satellite",
                protocol="SatelliteDataProvider",
                provider_name=_modis_provider.provider_name,
                status="fallback_local",
                is_external_enabled=True,
                notes="Free public ORNL DAAC MODIS MOD13Q1 16-day ~231.7 m representative-point NDVI with scale=0.0001, fill/QA gating & 1-hr cache. No SAR flood masks or district-wide NDWI.",
                external_dependency="Authenticated Sentinel-1 SAR / validated flood-extent masks & district-wide NDVI anomaly baselines.",
            ),
            ProviderCapabilityItem(
                domain="object_storage",
                protocol="ObjectStorageProvider",
                provider_name=_storage_provider.provider_name,
                status="local_ready",
                notes="Wraps existing LocalStorageBackend (EPHEMERAL_LOCAL durability, path-traversal safe).",
                external_dependency="Durable external object store (e.g., S3/GCS/MinIO) for multi-host persistence.",
            ),
            ProviderCapabilityItem(
                domain="hydrology_model",
                protocol="RiverDischargeConnector",
                provider_name="open_meteo_glofas_v4",
                status="fallback_local",
                is_external_enabled=True,
                notes="Request-triggered, 15-min cached GloFAS v4 modeled discharge (m³/s) with snapped grid coordinates; non-official.",
                external_dependency="Official CWC river stage gauges, upstream Nepal releases, and validated inundation rasters.",
            ),
            ProviderCapabilityItem(
                domain="soil_model",
                protocol="SoilMoistureConnector",
                provider_name="open_meteo_soil_moisture",
                status="fallback_local",
                is_external_enabled=True,
                notes="Request-triggered, 15-min cached Open-Meteo 5-depth soil moisture model (m³/m³) with snapped grid coordinates; non-official.",
                external_dependency="In-situ soil moisture probes, CGWB piezometers, crop-cutting surveys, and reservoir levels.",
            ),
            ProviderCapabilityItem(
                domain="population_grid",
                protocol="WorldPopExtract",
                provider_name="worldpop_r2024b_2025",
                status="benchmark_only",
                notes="Clipped 2025 modeled pilot population extracts (Gorakhpur & Mahoba); cannot report affected population without validated hazard footprint.",
                external_dependency="Independently validated time-appropriate hazard footprints & official census/exposure layers.",
            ),
            ProviderCapabilityItem(
                domain="official_alerts",
                protocol="PublicCAPFeedReader",
                provider_name="ndma_sachet_cap_rss",
                status="local_ready",
                is_external_enabled=True,
                notes="Reads free public NDMA SACHET CAP v1.2 alerts (XSLT HTML index + FetchXMLFile with ETag caching, 15-min TTL). Incoming only — never publishes alerts.",
                external_dependency="Authorized DM/UPSDMA/SACHET publishing gateway required for outbound emergency alerts.",
            ),
        ],
    )


@router.get("/official-alerts", response_model=OfficialAlertsFeedResponse)
async def get_official_alerts(
    location: Optional[str] = Query(None, description="Optional district slug to filter alerts (matches district or Uttar Pradesh)"),
    scope: str = Query("district_or_state", description="'district_or_state' or 'all_india'"),
) -> OfficialAlertsFeedResponse:
    clean_scope = "all_india" if scope.strip().lower() == "all_india" else "district_or_state"
    return await fetch_official_alerts(location=location, scope=clean_scope)  # type: ignore[arg-type]


@router.get("/gis/layers", response_model=GISCatalogReport)
def get_gis_layers() -> GISCatalogReport:
    return _map_provider.get_catalog()


@router.get("/elevation/{location}", response_model=ElevationSummary)
def get_elevation_summary(location: str) -> ElevationSummary:
    try:
        return _elevation_provider.get_elevation(location)
    except DataValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/satellite/{location}", response_model=SatelliteImageryStatus)
async def get_satellite_status(location: str) -> SatelliteImageryStatus:
    try:
        return await _modis_provider.fetch_ndvi(location)
    except DataValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/replay/{location}", response_model=HistoricalReplayReport)
def get_historical_replay(
    location: str,
    hazard: str = Query("flood"),
    dates: Optional[str] = Query(None, description="Optional comma-separated YYYY-MM-DD replay dates (max 12)"),
    mode: str = Query("verified"),
) -> HistoricalReplayReport:
    date_list = [p.strip() for p in dates.split(",") if p.strip()] if dates else None
    try:
        return _replay.replay(location, hazard=hazard, as_of_dates=date_list, mode=mode)  # type: ignore[arg-type]
    except (DataValidationError, SpatialAggregationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/impact/{location}", response_model=HumanImpactAssessment)
def get_human_impact(
    location: str,
    hazard: str = Query("flood"),
    as_of: Optional[str] = Query(None, description="Optional UTC ISO-8601 date/datetime for hazard footprint validity evaluation"),
) -> HumanImpactAssessment:
    return _impact.assess(location, hazard=hazard, as_of=as_of)


@router.get("/evacuation/{location}", response_model=EvacuationPlanResult)
def get_evacuation_plan(
    location: str,
    origin_node_id: Optional[str] = Query(None, description="Optional verified origin graph node ID"),
    as_of: Optional[str] = Query(None, description="Optional UTC ISO-8601 date/datetime for hazard footprint validity evaluation"),
) -> EvacuationPlanResult:
    return _evacuation.plan(location, origin_node_id=origin_node_id, as_of=as_of)


@router.post("/communications/draft", response_model=CommunicationDraft)
async def create_communication_draft(request: CommunicationDraftRequest) -> CommunicationDraft:
    try:
        return await _comms.create_draft(request)
    except (DataValidationError, SpatialAggregationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/communications/translate", response_model=TranslationResult)
async def translate_communication_draft(request: TranslateDraftRequest) -> TranslationResult:
    """Translates draft text EN<->HI via TranslationProvider local fallback (uncertified)."""
    return await _translation.translate(
        text=request.text,
        source_lang=request.source_language,
        target_lang=request.target_language,
    )


@router.get("/communications/outbox", response_model=List[OutboxRecord])
def list_communication_outbox(
    location_id: Optional[str] = Query(None, description="Optional district slug filter"),
) -> List[OutboxRecord]:
    try:
        return _notifications.list_outbox(location_id=location_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/communications/outbox/{draft_id}/review", response_model=OutboxRecord)
def review_communication_outbox(draft_id: str, request: OutboxReviewRequest) -> OutboxRecord:
    try:
        return _notifications.review(
            draft_id=draft_id,
            decision=request.decision,
            reviewer_name=request.reviewer_name,
            note=request.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/communications/outbox/{draft_id}/simulate-delivery", response_model=OutboxRecord)
def simulate_communication_delivery(draft_id: str) -> OutboxRecord:
    """Records simulated local outbox delivery ONLY after explicit human approval. Never sends real messages."""
    try:
        return _notifications.simulate_delivery(draft_id=draft_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/population/{location}", response_model=PopulationEstimate)
def get_population_estimate(location: str):
    try:
        return population_estimate(location)
    except DataValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/soil/{location}", response_model=SoilMoisture)
async def get_soil_moisture(location: str):
    try:
        return await soil_moisture(location)
    except DataValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/hydrology/{location}", response_model=RiverDischargeEstimate)
async def get_river_discharge(location: str):
    try:
        return await river_discharge(location)
    except DataValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
