"""
JalRakshak GeoShield — Centralized Typed Settings (Phase 1B)

Wraps existing module-level config constants in backend/app/core/config.py so all
legacy imports remain 100% compatible while new modules consume one typed object.
"""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import BaseModel

from . import config


class AppSettings(BaseModel):
    project_name: str
    version: str
    api_v1_prefix: str
    data_dir: Path
    uploads_dir: Path
    cors_origins: List[str]
    demo_mode: bool
    database_url: str
    data_staleness_hours: float
    live_data_enabled: bool
    live_cache_ttl_hours: float
    live_stale_threshold_hours: float
    live_request_timeout_seconds: float
    live_max_retries: int
    open_meteo_forecast_url: str
    open_meteo_archive_url: str
    gemini_api_key: str
    gemma_model_name: str
    gemma_api_url: str
    gemma_timeout_seconds: float
    max_query_length: int
    external_dispatch_enabled: bool = False  # Phase 8 guardrail: local drafts only


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Returns cached typed settings derived from core.config."""
    return AppSettings(
        project_name=config.PROJECT_NAME,
        version=config.VERSION,
        api_v1_prefix=config.API_V1_PREFIX,
        data_dir=config.DATA_DIR,
        uploads_dir=config.UPLOADS_DIR,
        cors_origins=list(config.CORS_ORIGINS),
        demo_mode=config.DEMO_MODE,
        database_url=config.DATABASE_URL,
        data_staleness_hours=config.DATA_STALENESS_HOURS,
        live_data_enabled=config.LIVE_DATA_ENABLED,
        live_cache_ttl_hours=config.LIVE_CACHE_TTL_HOURS,
        live_stale_threshold_hours=config.LIVE_STALE_THRESHOLD_HOURS,
        live_request_timeout_seconds=config.LIVE_REQUEST_TIMEOUT_SECONDS,
        live_max_retries=config.LIVE_MAX_RETRIES,
        open_meteo_forecast_url=config.OPEN_METEO_FORECAST_URL,
        open_meteo_archive_url=config.OPEN_METEO_ARCHIVE_URL,
        gemini_api_key=config.GEMINI_API_KEY,
        gemma_model_name=config.GEMMA_MODEL_NAME,
        gemma_api_url=config.GEMMA_API_URL,
        gemma_timeout_seconds=config.GEMMA_TIMEOUT_SECONDS,
        max_query_length=config.MAX_QUERY_LENGTH,
        external_dispatch_enabled=False,
    )
