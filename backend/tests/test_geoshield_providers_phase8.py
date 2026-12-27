"""
JalRakshak GeoShield — Provider Abstractions & Phase 8 Communications/Outbox Tests

All outbox/storage tests operate inside tmp_path so local workspace data is never mutated.
Zero network calls, zero paid APIs, and zero real message dispatch.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.api import geoshield as geoshield_api
from app.main import app
from app.providers.ai import AIProviderResult
from app.providers.geospatial import (
    LocalBenchmarkElevationProvider,
    LocalGeoJSONMapLayerProvider,
    ScientificStorageAdapter,
    UnavailableSatelliteDataProvider,
)
from app.providers.notifications import (
    LocalOutboxNotificationProvider,
    OutboxRecord,
)
from app.providers.translation import LocalGlossaryTranslationProvider
from app.schemas.geoshield import CommunicationDraftRequest
from app.services.communication_service import CommunicationDraftService
from app.services.storage_service import StorageTier


def test_translation_provider_en_hi_roundtrip_and_word_boundary():
    prov = LocalGlossaryTranslationProvider()

    # Identity short-circuit
    same = asyncio.run(prov.translate("Sample text", "en", "en"))
    assert same.translation_mode == "identity"
    assert same.translated_text == "Sample text"
    assert same.is_certified_translation is False

    # EN -> HI keeps numbers and translates caveats + avoids mangling "FLOW" / "SLOW"
    src = (
        "[LOCAL DRAFT ONLY — REQUIRES HUMAN REVIEW | NOT AN OFFICIAL WARNING]\n"
        "District: Gorakhpur | Hazard: Flood | Internal Assessment Level: LOW\n"
        "7d_rainfall_mm: 12.5 mm | SPI: data unavailable | FLOW SLOW"
    )
    res_hi = asyncio.run(prov.translate(src, "en", "hi"))
    assert res_hi.translation_mode == "local_glossary_fallback"
    assert res_hi.is_certified_translation is False
    assert res_hi.replaced_phrases_count >= 5
    assert "आधिकारिक चेतावनी नहीं" in res_hi.translated_text
    assert "गोरखपुर" in res_hi.translated_text
    assert "12.5 mm" in res_hi.translated_text
    assert "डेटा उपलब्ध नहीं" in res_hi.translated_text
    assert "FLOW SLOW" in res_hi.translated_text

    # HI -> EN translates core caveat back
    res_en = asyncio.run(prov.translate(res_hi.translated_text, "hi", "en"))
    assert res_en.translation_mode == "local_glossary_fallback"
    assert "NOT AN OFFICIAL WARNING" in res_en.translated_text
    assert "data unavailable" in res_en.translated_text


def test_local_outbox_lifecycle_guards_and_persistence(tmp_path: Path):
    outbox_file = tmp_path / "outbox.json"
    prov = LocalOutboxNotificationProvider(outbox_path=outbox_file)

    rec = OutboxRecord(
        draft_id="draft-test01",
        location_id="gorakhpur",
        hazard="flood",
        audience="district_officer",
        language="en",
        subject="[DRAFT] Gorakhpur Test",
        body="Draft body",
        data_mode="CACHED_VERIFIED",
        status="approved",  # Must be forced back to 'draft' on enqueue
        ai_provider_used="deterministic_local",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    saved = prov.enqueue(rec)
    assert saved.status == "draft"
    assert saved.is_simulated is True
    assert saved.external_dispatch_enabled is False
    assert saved.is_official_warning is False

    # Cannot simulate delivery before human approval
    with pytest.raises(ValueError, match="must be human-approved"):
        prov.simulate_delivery("draft-test01")

    # Reviewer name cannot be blank
    with pytest.raises(ValueError, match="reviewer_name"):
        prov.review("draft-test01", "approved", "   ")

    # Approve -> persists across fresh instance
    approved = prov.review("draft-test01", "approved", "Analyst A", "Checked numbers")
    assert approved.status == "approved"
    assert approved.reviewer_name == "Analyst A"
    assert approved.review_note == "Checked numbers"
    reloaded = LocalOutboxNotificationProvider(outbox_path=outbox_file).get("draft-test01")
    assert reloaded is not None and reloaded.status == "approved"

    # Simulate local delivery succeeds ONLY after approval
    delivered = prov.simulate_delivery("draft-test01")
    assert delivered.status == "simulated_delivered"
    assert delivered.delivery_channel == "local_outbox_simulated"
    assert delivered.is_simulated is True
    assert delivered.external_dispatch_enabled is False
    assert delivered.simulated_delivered_at is not None

    # Cannot re-review after simulated delivery
    with pytest.raises(ValueError, match="already been recorded"):
        prov.review("draft-test01", "rejected", "Analyst B")

    # Location filter
    assert len(prov.list_outbox("gorakhpur")) == 1
    assert prov.list_outbox("mahoba") == []

    # Corrupt outbox file fails explicitly
    bad_file = tmp_path / "corrupt.json"
    bad_file.write_text("{bad json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="unreadable"):
        LocalOutboxNotificationProvider(outbox_path=bad_file).list_outbox()


def test_map_elevation_satellite_and_storage_providers(tmp_path: Path):
    map_prov = LocalGeoJSONMapLayerProvider()
    cat = map_prov.get_catalog()
    assert len(cat.boundary_layers) >= 2

    elev = LocalBenchmarkElevationProvider().get_elevation("gorakhpur")
    assert elev.status == "benchmark_only"
    assert elev.is_raster_dem_available is False
    assert elev.benchmark_elevation_m is not None
    assert elev.slope_deg is None
    assert elev.twi is None

    sat = UnavailableSatelliteDataProvider().get_imagery_status("gorakhpur")
    assert sat.status == "unavailable"
    assert sat.is_imagery_available is False
    assert sat.is_flood_mask_available is False
    assert sat.ndwi_mean is None

    storage = ScientificStorageAdapter(root_dir=tmp_path / "uploads")
    storage.put(StorageTier.TEMPORARY_SPOOL, "sample.txt", b"hello geoshield")
    assert storage.get(StorageTier.TEMPORARY_SPOOL, "sample.txt") == b"hello geoshield"
    assert "sample.txt" in storage.list_keys(StorageTier.TEMPORARY_SPOOL)
    assert storage.get_status()["external_object_store_configured"] is False
    with pytest.raises(ValueError, match="Path traversal"):
        storage.put(StorageTier.TEMPORARY_SPOOL, "../escape.txt", b"nope")
    assert storage.delete(StorageTier.TEMPORARY_SPOOL, "sample.txt") is True


def test_communication_service_translates_external_ai_output_and_enqueues_outbox(tmp_path: Path):
    class _MockEnglishAI:
        provider_name = "mock_ai"
        model_name = "mock-1"

        async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
            return AIProviderResult(
                available=True,
                text="[LOCAL DRAFT ONLY — REQUIRES HUMAN REVIEW | NOT AN OFFICIAL WARNING]\nDistrict: Gorakhpur | Hazard: Flood",
                provider_name=self.provider_name,
                model_name=self.model_name,
            )

    outbox = LocalOutboxNotificationProvider(outbox_path=tmp_path / "outbox.json")
    svc = CommunicationDraftService(ai_provider=_MockEnglishAI(), notification_provider=outbox)
    draft = asyncio.run(
        svc.create_draft(
            CommunicationDraftRequest(
                location_id="gorakhpur",
                hazard="flood",
                audience="community_summary",
                language="hi",
                mode="verified",
            )
        )
    )
    assert draft.outbox_status == "draft"
    assert draft.speech_locale == "hi-IN"
    assert draft.translation_provider_used == "local_glossary_fallback"
    assert draft.translation_mode == "local_glossary_fallback"
    assert "गोरखपुर" in draft.body
    assert draft.external_dispatch_enabled is False
    assert outbox.get(draft.draft_id) is not None


def test_geoshield_provider_and_phase8_endpoints(tmp_path: Path, monkeypatch):
    iso_outbox = LocalOutboxNotificationProvider(outbox_path=tmp_path / "api_outbox.json")
    iso_comms = CommunicationDraftService(notification_provider=iso_outbox)
    monkeypatch.setattr(geoshield_api, "_notifications", iso_outbox)
    monkeypatch.setattr(geoshield_api, "_comms", iso_comms)

    client = TestClient(app)

    # Provider capability inventory
    prov_resp = client.get("/api/v1/geoshield/providers")
    assert prov_resp.status_code == 200
    prov_json = prov_resp.json()
    assert prov_json["external_dispatch_enabled"] is False
    assert prov_json["paid_services_enabled"] is False
    domains = {p["domain"] for p in prov_json["providers"]}
    assert {"rainfall", "ai_explanation", "translation", "notifications", "map_layers", "elevation", "satellite", "object_storage"} <= domains

    # Elevation & satellite honest endpoints (satellite mocked offline for determinism)
    from unittest.mock import AsyncMock, patch
    import httpx
    assert client.get("/api/v1/geoshield/elevation/gorakhpur").json()["status"] == "benchmark_only"
    with patch("app.providers.geospatial.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(side_effect=httpx.ConnectError("offline"))
        assert client.get("/api/v1/geoshield/satellite/gorakhpur").json()["status"] == "unavailable"

    # Translate endpoint
    tr_resp = client.post(
        "/api/v1/geoshield/communications/translate",
        json={"text": "District: Gorakhpur | data unavailable", "source_language": "en", "target_language": "hi"},
    )
    assert tr_resp.status_code == 200
    assert tr_resp.json()["is_certified_translation"] is False
    assert "गोरखपुर" in tr_resp.json()["translated_text"]

    # Full draft -> review -> simulate delivery API lifecycle
    draft_resp = client.post(
        "/api/v1/geoshield/communications/draft",
        json={"location_id": "gorakhpur", "hazard": "flood", "audience": "district_officer", "language": "en", "mode": "verified"},
    )
    assert draft_resp.status_code == 200
    draft_id = draft_resp.json()["draft_id"]

    # Must reject simulated delivery prior to human approval
    assert client.post(f"/api/v1/geoshield/communications/outbox/{draft_id}/simulate-delivery").status_code == 400

    # Approve via human review
    rev_resp = client.post(
        f"/api/v1/geoshield/communications/outbox/{draft_id}/review",
        json={"decision": "approved", "reviewer_name": "Officer Test", "note": "Looks accurate"},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["status"] == "approved"

    # Simulate local delivery
    sim_resp = client.post(f"/api/v1/geoshield/communications/outbox/{draft_id}/simulate-delivery")
    assert sim_resp.status_code == 200
    sim_body = sim_resp.json()
    assert sim_body["status"] == "simulated_delivered"
    assert sim_body["is_simulated"] is True
    assert sim_body["external_dispatch_enabled"] is False
    assert sim_body["is_official_warning"] is False

    # Outbox list includes record
    list_resp = client.get("/api/v1/geoshield/communications/outbox?location_id=gorakhpur")
    assert list_resp.status_code == 200
    assert any(r["draft_id"] == draft_id for r in list_resp.json())
