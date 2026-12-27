"""
JalRakshak GeoShield — Translation Provider Abstraction (Phase 8)

Provides a replaceable domain protocol for EN <-> HI draft translation with a
deterministic, zero-cost, zero-network local glossary/template fallback.
Never presents fallback output as a certified human translation.
"""

import re
from typing import Dict, List, Literal, Optional, Protocol, Tuple, runtime_checkable

from pydantic import BaseModel

TranslationMode = Literal["identity", "local_glossary_fallback", "external_provider", "unavailable"]


class TranslationResult(BaseModel):
    source_language: Literal["en", "hi"]
    target_language: Literal["en", "hi"]
    translated_text: str
    provider_name: str
    translation_mode: TranslationMode
    is_certified_translation: bool = False
    replaced_phrases_count: int = 0
    notice: str


@runtime_checkable
class TranslationProvider(Protocol):
    """Domain protocol for draft text translation providers."""

    provider_name: str

    async def translate(
        self,
        text: str,
        source_lang: Literal["en", "hi"],
        target_lang: Literal["en", "hi"],
    ) -> TranslationResult:
        ...


# Ordered longest-phrase-first so multi-word warnings translate cleanly before labels.
_EN_TO_HI_PHRASES: List[Tuple[str, str]] = [
    (
        "[LOCAL DRAFT ONLY — REQUIRES HUMAN REVIEW | NOT AN OFFICIAL WARNING]",
        "[स्थानीय ड्राफ्ट — मानव समीक्षा आवश्यक | आधिकारिक चेतावनी नहीं]",
    ),
    (
        "For official warnings or emergency orders, consult IMD, CWC, UPSDMA, and local District Magistrate bulletins.",
        "आधिकारिक चेतावनी या आपातकालीन आदेशों के लिए कृपया IMD, CWC, UPSDMA और स्थानीय जिला मजिस्ट्रेट बुलेटिन देखें।",
    ),
    (
        "Boundary: No river gauge depths, shelter locations, evacuation routes, or population impact counts are asserted.",
        "सीमा: इस ड्राफ्ट में नदी जलस्तर, आश्रय स्थल, निकासी मार्ग या प्रभावित जनसंख्या के आँकड़े शामिल नहीं हैं।",
    ),
    ("Internal Assessment Level:", "आंतरिक मूल्यांकन स्तर:"),
    ("Data completeness:", "डेटा पूर्णता:"),
    ("Primary Driver:", "मुख्य कारण:"),
    ("data unavailable", "डेटा उपलब्ध नहीं"),
    ("district_officer", "जिला अधिकारी"),
    ("community_summary", "समुदाय सारांश"),
    ("press_note", "प्रेस नोट"),
    ("District:", "जिला:"),
    ("Hazard:", "आपदा प्रकार:"),
    ("Audience:", "लक्षित पाठक:"),
    ("Flood", "बाढ़"),
    ("Drought", "सूखा"),
    ("flood", "बाढ़"),
    ("drought", "सूखा"),
    ("Gorakhpur", "गोरखपुर"),
    ("Mahoba", "महोबा"),
    ("Lucknow", "लखनऊ"),
    ("complete", "पूर्ण"),
    ("partial", "आंशिक"),
    ("missing", "अनुपलब्ध"),
    ("HIGH", "उच्च"),
    ("MODERATE", "मध्यम"),
    ("LOW", "निम्न"),
    ("UNAVAILABLE", "उपलब्ध नहीं"),
    ("7d_rainfall_mm", "7-दिन वर्षा (मिमी)"),
    ("30d_rainfall_mm", "30-दिन वर्षा (मिमी)"),
    ("90d_rainfall_mm", "90-दिन वर्षा (मिमी)"),
    ("spi_3", "SPI-3 सूचकांक"),
    ("data_completeness", "डेटा पूर्णता"),
    ("hydrological_inundation_available", "जल-भराव हाइड्रोलॉजिकल डेटा उपलब्ध"),
    ("agricultural_drought_confirmed", "कृषि सूखा पुष्टि"),
]

_HI_TO_EN_PHRASES: List[Tuple[str, str]] = [
    (hi, en) for en, hi in _EN_TO_HI_PHRASES if en not in ("flood", "drought")
] + [
    ("आधिकारिक निकासी या आपातकालीन आदेशों के लिए कृपया जिला मजिस्ट्रेट / UPSDMA बुलेटिन देखें।",
     "For official evacuation or emergency orders, consult District Magistrate / UPSDMA bulletins."),
    ("उच्च", "HIGH"),
    ("मध्यम", "MODERATE"),
    ("निम्न", "LOW"),
]


class LocalGlossaryTranslationProvider:
    """Zero-cost, offline deterministic EN <-> HI glossary/phrase fallback."""

    provider_name: str = "local_glossary_fallback"

    async def translate(
        self,
        text: str,
        source_lang: Literal["en", "hi"],
        target_lang: Literal["en", "hi"],
    ) -> TranslationResult:
        if source_lang == target_lang:
            return TranslationResult(
                source_language=source_lang,
                target_language=target_lang,
                translated_text=text,
                provider_name=self.provider_name,
                translation_mode="identity",
                is_certified_translation=False,
                replaced_phrases_count=0,
                notice="Source and target language match; no translation applied.",
            )

        pairs = _EN_TO_HI_PHRASES if (source_lang == "en" and target_lang == "hi") else _HI_TO_EN_PHRASES
        out = text
        replacements = 0
        for src_phrase, dst_phrase in pairs:
            if src_phrase in out:
                # Word-boundary guard for short ASCII keys like LOW/HIGH so words aren't mangled.
                if re.fullmatch(r"[A-Za-z]+", src_phrase):
                    updated, n = re.subn(rf"\b{re.escape(src_phrase)}\b", dst_phrase, out)
                    out = updated
                    replacements += n
                else:
                    replacements += out.count(src_phrase)
                    out = out.replace(src_phrase, dst_phrase)

        return TranslationResult(
            source_language=source_lang,
            target_language=target_lang,
            translated_text=out,
            provider_name=self.provider_name,
            translation_mode="local_glossary_fallback",
            is_certified_translation=False,
            replaced_phrases_count=replacements,
            notice=(
                "Uncertified offline glossary/template translation fallback. Free-form text may remain "
                "partially untranslated; human bilingual review is mandatory before any external use."
            ),
        )


def get_translation_provider() -> TranslationProvider:
    """Returns default local zero-cost translation provider (no external paid APIs)."""
    return LocalGlossaryTranslationProvider()
