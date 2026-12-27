"""
JalRakshak GeoShield — Optional AI Explanation Provider Abstraction (Phase 1B)

Separates grounded deterministic synthesis from optional external LLM runtimes.
No network call or paid API invocation ever happens unless explicitly configured.
"""

import logging
from typing import Optional, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel

from ..core.settings import AppSettings, get_settings

logger = logging.getLogger("jalrakshak.providers.ai")


class AIProviderResult(BaseModel):
    available: bool
    text: Optional[str] = None
    provider_name: str
    model_name: str
    reason: Optional[str] = None


@runtime_checkable
class AIExplanationProvider(Protocol):
    """Protocol for optional explanation/drafting providers."""

    provider_name: str
    model_name: str

    async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
        ...


class NoOpAIProvider:
    """Default zero-cost, zero-network provider signaling deterministic fallback."""

    def __init__(self, model_name: str = "deterministic-grounded-rules", reason: str = "No external AI provider configured"):
        self.provider_name = "deterministic_local"
        self.model_name = model_name
        self._reason = reason

    async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
        return AIProviderResult(
            available=False,
            text=None,
            provider_name=self.provider_name,
            model_name=self.model_name,
            reason=self._reason,
        )


class GoogleGemmaProvider:
    """Optional Google-hosted Gemma API adapter; never invokes remote API without a configured key."""

    def __init__(self, api_url: str, model_name: str, api_key: str, timeout_seconds: float = 5.0):
        self.provider_name = "google_gemma_api"
        self.model_name = model_name
        self._api_url = api_url
        self._api_key = api_key
        self._timeout = timeout_seconds

    async def generate(self, prompt: str, system_instruction: str) -> AIProviderResult:
        if not self._api_key:
            return AIProviderResult(
                available=False,
                text=None,
                provider_name=self.provider_name,
                model_name=self.model_name,
                reason="GEMINI_API_KEY not configured",
            )
        endpoint = f"{self._api_url.rstrip('/')}/{self.model_name}:generateContent?key={self._api_key}"
        payload = {
            "contents": [
                {"role": "user", "parts": [{"text": f"{system_instruction}\n\n{prompt}"}]}
            ],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 512},
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(endpoint, json=payload, headers={"Content-Type": "application/json"})
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates", [])
                    if candidates and isinstance(candidates, list):
                        parts = candidates[0].get("content", {}).get("parts", [])
                        if parts and isinstance(parts[0].get("text"), str) and parts[0]["text"].strip():
                            return AIProviderResult(
                                available=True,
                                text=parts[0]["text"].strip(),
                                provider_name=self.provider_name,
                                model_name=self.model_name,
                            )
                return AIProviderResult(
                    available=False,
                    text=None,
                    provider_name=self.provider_name,
                    model_name=self.model_name,
                    reason=f"Provider responded with HTTP {resp.status_code}",
                )
        except Exception as exc:
            logger.info("Optional AI provider unavailable (%s)", type(exc).__name__)
            return AIProviderResult(
                available=False,
                text=None,
                provider_name=self.provider_name,
                model_name=self.model_name,
                reason=type(exc).__name__,
            )


def get_ai_provider(settings: Optional[AppSettings] = None) -> AIExplanationProvider:
    """Returns optional remote provider only when explicitly configured with credentials."""
    cfg = settings or get_settings()
    if cfg.gemini_api_key:
        return GoogleGemmaProvider(
            api_url=cfg.gemma_api_url,
            model_name=cfg.gemma_model_name,
            api_key=cfg.gemini_api_key,
            timeout_seconds=cfg.gemma_timeout_seconds,
        )
    return NoOpAIProvider(model_name=cfg.gemma_model_name)
