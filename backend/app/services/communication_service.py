"""
JalRakshak GeoShield — Phase 8 AI-Assisted Communication Service (Local Drafts Only)

Generates structured draft advisories grounded strictly in computed backend assessments.
External dispatch (SMS/WhatsApp/email/push) is explicitly disabled; every draft requires
human review and approval before any operational use.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
import uuid

from ..providers.ai import AIExplanationProvider, get_ai_provider
from ..providers.notifications import (
    NotificationProvider,
    OutboxRecord,
    get_notification_provider,
)
from ..providers.translation import (
    TranslationProvider,
    get_translation_provider,
)
from ..schemas.geoshield import CommunicationDraft, CommunicationDraftRequest
from .drought_intelligence import DroughtIntelligenceService
from .flood_intelligence import FloodIntelligenceService


class CommunicationDraftService:
    """Creates local, human-review-required communication drafts with optional AI phrasing."""

    def __init__(
        self,
        flood_service: Optional[FloodIntelligenceService] = None,
        drought_service: Optional[DroughtIntelligenceService] = None,
        ai_provider: Optional[AIExplanationProvider] = None,
        translation_provider: Optional[TranslationProvider] = None,
        notification_provider: Optional[NotificationProvider] = None,
    ):
        self._flood = flood_service or FloodIntelligenceService()
        self._drought = drought_service or DroughtIntelligenceService()
        self._ai_provider = ai_provider
        self._translation_provider = translation_provider or get_translation_provider()
        self._notification_provider = notification_provider or get_notification_provider()

    @staticmethod
    def _format_val(val: Any, unit: str = "") -> str:
        if val is None:
            return "data unavailable"
        suffix = f" {unit}" if unit else ""
        return f"{val:.1f}{suffix}" if isinstance(val, (int, float)) else f"{val}{suffix}"

    @classmethod
    def _deterministic_body(
        cls,
        req: CommunicationDraftRequest,
        district_name: str,
        risk_level: str,
        completeness: str,
        indicators: Dict[str, Any],
        primary_driver: str,
    ) -> str:
        if req.language == "hi":
            lines = [
                f"[स्थानीय ड्राफ्ट — मानव समीक्षा आवश्यक | आधिकारिक चेतावनी नहीं]",
                f"जिला: {district_name} | आपदा प्रकार: {'बाढ़' if req.hazard == 'flood' else 'सूखा'}",
                f"आंतरिक मूल्यांकन स्तर: {risk_level} (डेटा पूर्णता: {completeness})",
                f"मुख्य कारण: {primary_driver}",
                "आधिकारिक निकासी या आपातकालीन आदेशों के लिए कृपया जिला मजिस्ट्रेट / UPSDMA बुलेटिन देखें।",
            ]
            return "\n".join(lines)

        lines = [
            "[LOCAL DRAFT ONLY — REQUIRES HUMAN REVIEW | NOT AN OFFICIAL WARNING]",
            f"District: {district_name} | Hazard: {req.hazard.capitalize()} | Audience: {req.audience}",
            f"Internal Assessment Level: {risk_level.upper()} (Data completeness: {completeness})",
            f"Primary Driver: {primary_driver}",
        ]
        for key, value in indicators.items():
            lines.append(f"- {key}: {value}")
        lines.append(
            "Boundary: No river gauge depths, shelter locations, evacuation routes, or population impact counts are asserted."
        )
        lines.append(
            "For official warnings or emergency orders, consult IMD, CWC, UPSDMA, and local District Magistrate bulletins."
        )
        return "\n".join(lines)

    async def create_draft(self, request: CommunicationDraftRequest) -> CommunicationDraft:
        if request.hazard == "flood":
            report = self._flood.assess(request.location_id, mode=request.mode)
            ind_map = {i.indicator_id: i for i in report.assessment.indicators}
            grounding = {
                "7d_rainfall_mm": self._format_val(ind_map.get("flood_precip_7d_accum").value if "flood_precip_7d_accum" in ind_map else None, "mm"),
                "30d_rainfall_mm": self._format_val(ind_map.get("flood_precip_30d_accum").value if "flood_precip_30d_accum" in ind_map else None, "mm"),
                "data_completeness": report.data_completeness,
                "hydrological_inundation_available": report.hydrological_inundation_available,
            }
            assessment = report.assessment
        else:
            report = self._drought.assess(request.location_id, mode=request.mode)
            ind_map = {i.indicator_id: i for i in report.assessment.indicators}
            grounding = {
                "90d_rainfall_mm": self._format_val(ind_map.get("drought_precip_90d_accum").value if "drought_precip_90d_accum" in ind_map else None, "mm"),
                "spi_3": self._format_val(ind_map.get("drought_spi_3").value if "drought_spi_3" in ind_map else None),
                "data_completeness": report.data_completeness,
                "agricultural_drought_confirmed": report.agricultural_drought_confirmed,
            }
            assessment = report.assessment

        district_name = assessment.location.name
        subject = f"[DRAFT] {district_name} {request.hazard.capitalize()} Assessment Summary ({assessment.risk_level.upper()})"
        fallback_body = self._deterministic_body(
            req=request,
            district_name=district_name,
            risk_level=assessment.risk_level,
            completeness=assessment.data_completeness or "partial",
            indicators=grounding,
            primary_driver=assessment.primary_risk_driver or "See assessment indicators.",
        )

        provider = self._ai_provider or get_ai_provider()
        system_prompt = (
            "Draft a concise, factual advisory note strictly from the provided grounded JSON values. "
            "Never invent numbers, river levels, shelter names, routes, or evacuation orders. "
            "Preserve 'data unavailable' verbatim when any value is missing. "
            "Include a clear note that this is a local draft requiring human approval, not an official warning."
        )
        ai_result = await provider.generate(
            prompt=f"District: {district_name}\nHazard: {request.hazard}\nLanguage: {request.language}\nGrounding: {grounding}\nDriver: {assessment.primary_risk_driver}",
            system_instruction=system_prompt,
        )

        body = ai_result.text if (ai_result.available and ai_result.text) else fallback_body
        translation_provider_used: Optional[str] = None
        translation_mode: Optional[str] = None
        # When an external AI returns English text for a Hindi request, run local fallback translation transparently.
        if ai_result.available and ai_result.text and request.language == "hi":
            tr = await self._translation_provider.translate(body, source_lang="en", target_lang="hi")
            translation_provider_used = tr.provider_name
            translation_mode = tr.translation_mode
            if tr.translation_mode != "identity":
                body = tr.translated_text
        elif request.language == "hi":
            translation_provider_used = self._translation_provider.provider_name
            translation_mode = "local_template_hi"
        else:
            translation_provider_used = self._translation_provider.provider_name
            translation_mode = "identity"

        limitations = [
            "Local draft only: external delivery (SMS/WhatsApp/email/push) is disabled; outbox delivery is simulated locally.",
            "Requires human review and approval before any operational communication.",
            "Not an official government warning or evacuation order.",
        ]
        if not ai_result.available:
            limitations.append(f"Generated via deterministic local template ({ai_result.reason or 'AI runtime unavailable'}).")

        draft_id = f"draft-{uuid.uuid4().hex[:12]}"
        generated_at = datetime.now(timezone.utc).isoformat()
        speech_locale = "hi-IN" if request.language == "hi" else "en-IN"
        ai_used = ai_result.provider_name if ai_result.available else "deterministic_local"

        outbox_rec = self._notification_provider.enqueue(
            OutboxRecord(
                draft_id=draft_id,
                location_id=assessment.location.location_id,
                hazard=request.hazard,
                audience=request.audience,
                language=request.language,
                subject=subject,
                body=body,
                data_mode=assessment.data_mode,
                status="draft",
                ai_provider_used=ai_used,
                translation_provider_used=translation_provider_used,
                translation_mode=translation_mode,
                grounding_indicators=grounding,
                limitations=limitations,
                created_at=generated_at,
            )
        )

        return CommunicationDraft(
            draft_id=outbox_rec.draft_id,
            location_id=outbox_rec.location_id,
            hazard=outbox_rec.hazard,
            audience=outbox_rec.audience,
            language=outbox_rec.language,
            data_mode=assessment.data_mode,
            delivery_mode="local_draft_only",
            external_dispatch_enabled=False,
            requires_human_approval=True,
            is_official_warning=False,
            ai_provider_used=ai_used,
            ai_runtime_available=ai_result.available,
            translation_provider_used=translation_provider_used,
            translation_mode=translation_mode,
            outbox_status=outbox_rec.status,
            is_simulated_delivery=True,
            speech_locale=speech_locale,
            subject=subject,
            body=body,
            grounding_indicators=grounding,
            limitations=limitations,
            generated_at=generated_at,
        )
