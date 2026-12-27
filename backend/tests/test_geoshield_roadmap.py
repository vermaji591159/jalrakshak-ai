"""
JalRakshak GeoShield — Phases 1B–9 Foundation & Honest-Gap Tests
"""

import time
import asyncio
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.settings import AppSettings, get_settings
from app.db.base import Base
from app.db.models.precipitation import DailyPrecipitation
from app.db.models.region import Region
from app.main import app
from app.providers.ai import AIExplanationProvider, AIProviderResult, NoOpAIProvider, get_ai_provider
from app.repositories.precipitation_repo import DefaultPrecipitationRepository
from app.repositories.protocols import PrecipitationRepository, RegionRepository
from app.repositories.region_repo import DefaultRegionRepository
from app.services.communication_service import CommunicationDraftService
from app.schemas.geoshield import CommunicationDraftRequest

client = TestClient(app)


# Phase 1B: Repositories, AI separation & centralized settings
def test_phase1b_repositories_and_settings():
    settings = get_settings()
    assert isinstance(settings, AppSettings)
    assert settings.external_dispatch_enabled is False

    region_repo = DefaultRegionRepository()
    assert isinstance(region_repo, RegionRepository)
    up_districts = region_repo.list_regions(region_type="district", state="UP")
    assert len(up_districts) >= 2
    assert region_repo.get_region("district-gorakhpur") is not None

    # In-memory SQLite precipitation repo preserves None vs 0.0
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        db.add(Region(id="district-gorakhpur", code="IN-UP-GOR", name="Gorakhpur", region_type="district", country_code="IN", state_code="UP", is_active=True))
        db.add(DailyPrecipitation(region_id="district-gorakhpur", observation_date=date(2026, 10, 1), rainfall_mm=0.0, data_source="test", quality_status="observed"))
        db.add(DailyPrecipitation(region_id="district-gorakhpur", observation_date=date(2026, 10, 2), rainfall_mm=None, data_source="test", quality_status="missing"))
        db.commit()

        precip_repo = DefaultPrecipitationRepository(db=db)
        assert isinstance(precip_repo, PrecipitationRepository)
        res = precip_repo.get_daily_series("gorakhpur", start_date="2026-10-01", end_date="2026-10-02", mode="verified")
        assert res.source_id == "database_daily_precipitation"
        assert res.observed_days == 1
        assert res.missing_days == 1
        assert res.records[0].is_zero_measured is True
        assert res.records[1].is_missing is True


def test_phase1b_ai_provider_defaults_to_noop_without_key():
    no_key_settings = get_settings().model_copy(update={"gemini_api_key": ""})
    provider = get_ai_provider(no_key_settings)
    assert isinstance(provider, AIExplanationProvider)
    assert isinstance(provider, NoOpAIProvider)
    result = asyncio.run(provider.generate("test", "system"))
    assert result.available is False
    assert result.text is None


# Phase 2: Provenance audit grounded in actual local files
def test_phase2_provenance_audit_endpoint():
    resp = client.get("/api/v1/geoshield/provenance")
    assert resp.status_code == 200
    data = resp.json()
    assert data["registered_sources_count"] >= 4
    filenames = {d["filename"] for d in data["datasets"]}
    assert "gorakhpur_chirps_daily_verified.csv" in filenames
    assert "mahoba_chirps_daily_verified.csv" in filenames
    for ds in data["datasets"]:
        assert ds["exists"] is True
        assert ds["sha256_prefix"] is not None
        assert ds["row_count"] >= 4000
        assert ds["missing_rainfall_count"] == 0


# Phase 3 & 4: Flood & Drought intelligence honest gaps
def test_phase3_and_phase4_intelligence_disclose_missing_inputs():
    flood = client.get("/api/v1/geoshield/flood/gorakhpur?mode=verified")
    assert flood.status_code == 200
    f_data = flood.json()
    assert f_data["hydrological_inundation_available"] is False
    assert f_data["meteorological_loading_available"] is True
    assert any(g["input_id"] == "river_stage_gauge_m" for g in f_data["missing_inputs"])

    drought = client.get("/api/v1/geoshield/drought/mahoba?mode=verified")
    assert drought.status_code == 200
    d_data = drought.json()
    assert d_data["agricultural_drought_confirmed"] is False
    assert d_data["meteorological_deficit_available"] is True
    assert any(g["input_id"] == "root_zone_soil_moisture" for g in d_data["missing_inputs"])


# Phase 5: GIS catalog reflects real GeoJSON files on disk
def test_phase5_gis_layers_catalog():
    resp = client.get("/api/v1/geoshield/gis/layers")
    assert resp.status_code == 200
    data = resp.json()
    assert data["crs"] == "EPSG:4326"
    layer_ids = {l["layer_id"] for l in data["boundary_layers"]}
    assert "district-gorakhpur" in layer_ids
    assert "district-mahoba" in layer_ids
    for layer in data["boundary_layers"]:
        assert layer["is_polygon_available"] is True
        assert layer["feature_count"] >= 1
        assert layer["bbox"] is not None
    assert any(m["input_id"] == "road_network_graph" for m in data["missing_layers"])


# Phase 6 & 7: Strict no-fabrication human impact & evacuation
def test_phase6_human_impact_never_fabricates():
    resp = client.get("/api/v1/geoshield/impact/gorakhpur?hazard=flood")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "data_unavailable"
    assert data["data_mode"] == "DATA_PENDING"
    assert data["affected_population"] is None
    assert data["exposed_households"] is None
    assert data["exposed_hospitals"] is None
    assert data["exposed_schools"] is None
    assert data["exposed_roads_km"] is None
    assert data["exposed_cropland_ha"] is None
    assert len(data["missing_datasets"]) >= 4


def test_phase7_evacuation_never_fabricates_routes_or_shelters():
    resp = client.get("/api/v1/geoshield/evacuation/gorakhpur")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "unavailable"
    assert data["data_mode"] == "DATA_PENDING"
    assert data["is_operational_route"] is False
    assert data["shelters"] == []
    assert data["routes"] == []
    assert "UPSDMA" in data["official_guidance"]


# Phase 8: Local-draft-only communication with optional AI provider
def test_phase8_communication_draft_local_only_and_hindi():
    resp_en = client.post(
        "/api/v1/geoshield/communications/draft",
        json={"location_id": "gorakhpur", "hazard": "flood", "audience": "district_officer", "language": "en", "mode": "verified"},
    )
    assert resp_en.status_code == 200
    en_data = resp_en.json()
    assert en_data["delivery_mode"] == "local_draft_only"
    assert en_data["external_dispatch_enabled"] is False
    assert en_data["requires_human_approval"] is True
    assert en_data["is_official_warning"] is False
    assert en_data["ai_provider_used"] == "deterministic_local"
    assert "NOT AN OFFICIAL WARNING" in en_data["body"]

    resp_hi = client.post(
        "/api/v1/geoshield/communications/draft",
        json={"location_id": "lucknow", "hazard": "drought", "audience": "community_summary", "language": "hi", "mode": "verified"},
    )
    assert resp_hi.status_code == 200
    hi_data = resp_hi.json()
    assert hi_data["grounding_indicators"]["90d_rainfall_mm"] == "data unavailable"
    assert "आधिकारिक चेतावनी नहीं" in hi_data["body"]


def test_phase8_communication_supports_injected_ai_provider():
    class FakeAI:
        provider_name = "fake_local_provider"
        model_name = "fake-1"

        async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
            return AIProviderResult(
                available=True,
                text="[DRAFT] Grounded local summary from fake provider.",
                provider_name=self.provider_name,
                model_name=self.model_name,
            )

    svc = CommunicationDraftService(ai_provider=FakeAI())
    draft = asyncio.run(svc.create_draft(CommunicationDraftRequest(location_id="mahoba", hazard="drought")))
    assert draft.ai_runtime_available is True
    assert draft.ai_provider_used == "fake_local_provider"
    assert draft.external_dispatch_enabled is False
    assert draft.requires_human_approval is True


# Phase 9: Roadmap status & local performance smoke check
def test_phase9_status_and_local_latency():
    t0 = time.perf_counter()
    status = client.get("/api/v1/geoshield/status")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert status.status_code == 200
    data = status.json()
    assert data["external_dispatch_enabled"] is False
    phase_map = {p["phase"]: p["status"] for p in data["phases"]}
    assert phase_map["1A"] == "completed"
    assert phase_map["1B"] == "completed"
    assert phase_map["2"] == "completed"
    assert phase_map["6"] == "blocked_by_data"
    assert phase_map["7"] == "blocked_by_data"
    assert phase_map["8"] == "completed"
    assert elapsed_ms < 2000.0


def test_phase1b_assistant_routes_through_ai_provider_and_regions_repo():
    from app.engine.assistant_engine import GroundedAssistantEngine

    class FakeAssistantAI:
        provider_name = "fake_assistant_provider"
        model_name = "fake-gemma"

        async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
            return AIProviderResult(
                available=True,
                text="Grounded reply from injected AIExplanationProvider.",
                provider_name=self.provider_name,
                model_name=self.model_name,
            )

    reply = asyncio.run(
        GroundedAssistantEngine.process_chat(
            query="Explain rainfall in Gorakhpur",
            location="gorakhpur",
            mode="verified",
            ai_provider=FakeAssistantAI(),
        )
    )
    assert reply.runtime_status == "available"
    assert reply.answer == "Grounded reply from injected AIExplanationProvider."

    # Verify default runtime without API key uses NoOpAIProvider cleanly
    ok, text = asyncio.run(
        GroundedAssistantEngine.query_hosted_gemma_runtime(
            prompt="test", system_instruction="sys", provider=NoOpAIProvider()
        )
    )
    assert ok is False
    assert text is None

    # Verify regions API backed by DefaultRegionRepository
    list_resp = client.get("/api/v1/regions?region_type=district&state=UP")
    assert list_resp.status_code == 200
    assert any(r["id"] == "district-gorakhpur" for r in list_resp.json())

    detail_resp = client.get("/api/v1/regions/district-gorakhpur")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["name"] == "Gorakhpur"
