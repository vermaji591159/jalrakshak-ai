"""
JalRakshak GeoShield — Typed Schemas for Phases 2–9
"""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from .common import DataCompleteness, DataMode, HazardAssessmentResponse


class DatasetArtifactAudit(BaseModel):
    """Computed metadata for a real on-disk dataset file."""

    filename: str
    district_id: Optional[str] = None
    data_role: str
    exists: bool
    size_bytes: Optional[int] = None
    sha256_prefix: Optional[str] = None
    row_count: Optional[int] = None
    missing_rainfall_count: Optional[int] = None
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    data_age_hours: Optional[float] = None
    is_stale: bool = True
    attribution_note: str


class ProvenanceAuditReport(BaseModel):
    """Phase 2 environmental data infrastructure & provenance summary."""

    generated_at: str
    staleness_threshold_hours: float
    datasets: List[DatasetArtifactAudit] = Field(default_factory=list)
    registered_sources_count: int = 0
    source_ids: List[str] = Field(default_factory=list)
    live_data_enabled: bool = False
    limitations: List[str] = Field(default_factory=list)


class InputGap(BaseModel):
    """Explicitly declares an unavailable scientific or operational input."""

    input_id: str
    name: str
    status: Literal["missing", "unintegrated", "manual_only"] = "missing"
    impact: str


class FloodIntelligenceReport(BaseModel):
    """Phase 3 honest flood intelligence output separating rainfall loading from river hydraulics."""

    location_id: str
    assessment: HazardAssessmentResponse
    data_completeness: DataCompleteness
    meteorological_loading_available: bool
    hydrological_inundation_available: bool = False
    missing_inputs: List[InputGap] = Field(default_factory=list)
    validation_notes: List[str] = Field(default_factory=list)


class DroughtIntelligenceReport(BaseModel):
    """Phase 4 honest drought intelligence output separating rainfall deficit from crop/soil truth."""

    location_id: str
    assessment: HazardAssessmentResponse
    data_completeness: DataCompleteness
    meteorological_deficit_available: bool
    agricultural_drought_confirmed: bool = False
    missing_inputs: List[InputGap] = Field(default_factory=list)
    validation_notes: List[str] = Field(default_factory=list)


class GISBoundaryLayerSummary(BaseModel):
    """Summary of an actual GeoJSON boundary or local inventory file on disk."""

    layer_id: str
    district_id: str
    filename: str
    crs: str = "EPSG:4326"
    feature_count: int
    geometry_types: List[str] = Field(default_factory=list)
    bbox: Optional[Dict[str, float]] = None
    size_bytes: int
    is_polygon_available: bool
    layer_role: str = "boundary"
    is_informational_only: bool = False
    license: Optional[str] = None
    attribution: Optional[str] = None
    source: Optional[str] = None
    retrieved_at: Optional[str] = None
    source_sha256: Optional[str] = None
    feature_counts_by_class: Optional[Dict[str, int]] = None
    coverage_limitation: Optional[str] = None


class GISCatalogReport(BaseModel):
    """Phase 5 GIS inventory grounded in real files on disk."""

    generated_at: str
    crs: str = "EPSG:4326"
    boundary_layers: List[GISBoundaryLayerSummary] = Field(default_factory=list)
    local_input_layers: List[GISBoundaryLayerSummary] = Field(default_factory=list)
    validation_errors: List[str] = Field(default_factory=list)
    missing_layers: List[InputGap] = Field(default_factory=list)
    disclaimer: str


class HumanImpactAssessment(BaseModel):
    """Phase 6 human impact foundation — never fabricates population or infrastructure counts."""

    location_id: str
    hazard: str
    status: Literal["available", "partial", "data_unavailable"] = "data_unavailable"
    data_mode: DataMode = "DATA_PENDING"
    affected_population: Optional[int] = None
    exposed_households: Optional[int] = None
    exposed_hospitals: Optional[int] = None
    exposed_schools: Optional[int] = None
    exposed_roads_km: Optional[float] = None
    exposed_cropland_ha: Optional[float] = None
    is_synthetic_input: bool = False
    verified_features_used: int = 0
    unverified_features_excluded: int = 0
    data_sources_used: List[str] = Field(default_factory=list)
    validation_errors: List[str] = Field(default_factory=list)
    missing_datasets: List[InputGap] = Field(default_factory=list)
    disclaimer: str


class EvacuationShelter(BaseModel):
    shelter_id: str
    name: str
    latitude: float
    longitude: float
    capacity: Optional[int] = None
    source: str
    verified: bool = False


class EvacuationRoute(BaseModel):
    route_id: str
    origin_label: str
    destination_shelter_id: str
    distance_km: Optional[float] = None
    path_node_ids: List[str] = Field(default_factory=list)
    source: str
    verified: bool = False
    is_operational: bool = False


class EvacuationPlanResult(BaseModel):
    """Phase 7 evacuation planning foundation — never fabricates routes or shelters."""

    location_id: str
    status: Literal["available", "candidate_available", "unavailable"] = "unavailable"
    data_mode: DataMode = "DATA_PENDING"
    is_operational_route: bool = False
    closures_integrated: bool = False
    is_synthetic_input: bool = False
    origin_node_id: Optional[str] = None
    unverified_shelters_excluded: int = 0
    excluded_unverified_edges: int = 0
    excluded_closed_edges: int = 0
    excluded_hazard_edges: int = 0
    shelters: List[EvacuationShelter] = Field(default_factory=list)
    routes: List[EvacuationRoute] = Field(default_factory=list)
    data_sources_used: List[str] = Field(default_factory=list)
    validation_errors: List[str] = Field(default_factory=list)
    missing_inputs: List[InputGap] = Field(default_factory=list)
    official_guidance: str
    disclaimer: str


class CommunicationDraftRequest(BaseModel):
    location_id: str = Field(..., min_length=1)
    hazard: Literal["flood", "drought"] = "flood"
    audience: Literal["district_officer", "community_summary", "press_note"] = "district_officer"
    language: Literal["en", "hi"] = "en"
    mode: Literal["verified", "demo", "live"] = "verified"


class CommunicationDraft(BaseModel):
    """Phase 8 AI-assisted local draft only — external dispatch disabled."""

    draft_id: str
    location_id: str
    hazard: str
    audience: str
    language: str
    data_mode: DataMode
    delivery_mode: Literal["local_draft_only"] = "local_draft_only"
    external_dispatch_enabled: bool = False
    requires_human_approval: bool = True
    is_official_warning: bool = False
    ai_provider_used: str
    ai_runtime_available: bool
    translation_provider_used: Optional[str] = None
    translation_mode: Optional[str] = None
    outbox_status: Literal["draft", "approved", "rejected", "simulated_delivered"] = "draft"
    is_simulated_delivery: bool = True
    speech_locale: Literal["en-IN", "hi-IN"] = "en-IN"
    subject: str
    body: str
    grounding_indicators: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    generated_at: str


class TranslateDraftRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    source_language: Literal["en", "hi"]
    target_language: Literal["en", "hi"]


class OutboxReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    reviewer_name: str = Field(..., min_length=1, max_length=120)
    note: Optional[str] = Field(default=None, max_length=500)


class ProviderCapabilityItem(BaseModel):
    domain: str
    protocol: str
    provider_name: str
    status: Literal["local_ready", "fallback_local", "benchmark_only", "simulated_local", "unavailable"]
    is_external_enabled: bool = False
    is_simulated: bool = False
    notes: str
    external_dependency: Optional[str] = None


class ProviderCapabilitiesResponse(BaseModel):
    generated_at: str
    external_dispatch_enabled: bool = False
    paid_services_enabled: bool = False
    providers: List[ProviderCapabilityItem] = Field(default_factory=list)


class PhaseReadinessItem(BaseModel):
    phase: str
    title: str
    status: Literal["completed", "foundation_only", "blocked_by_data"]
    notes: str


class GeoShieldStatusResponse(BaseModel):
    project: str = "JalRakshak GeoShield"
    generated_at: str
    external_dispatch_enabled: bool = False
    phases: List[PhaseReadinessItem] = Field(default_factory=list)
