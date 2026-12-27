"""
JalRakshak GeoShield — Data & AI Provider Adapters
"""

from .rainfall import RainfallDatasetProvider, CachedRainfallDatasetProvider
from .ai import (
    AIExplanationProvider,
    AIProviderResult,
    GoogleGemmaProvider,
    NoOpAIProvider,
    get_ai_provider,
)
from .translation import (
    TranslationProvider,
    TranslationResult,
    LocalGlossaryTranslationProvider,
    get_translation_provider,
)
from .notifications import (
    NotificationProvider,
    OutboxRecord,
    OutboxStatus,
    LocalOutboxNotificationProvider,
    get_notification_provider,
)
from .geospatial import (
    MapLayerProvider,
    LocalGeoJSONMapLayerProvider,
    ElevationDataProvider,
    ElevationSummary,
    LocalBenchmarkElevationProvider,
    SatelliteDataProvider,
    SatelliteImageryStatus,
    MODISNDVISatelliteProvider,
    UnavailableSatelliteDataProvider,
    parse_modis_ndvi_bundle,
    ObjectStorageProvider,
    ScientificStorageAdapter,
)

__all__ = [
    "RainfallDatasetProvider",
    "CachedRainfallDatasetProvider",
    "AIExplanationProvider",
    "AIProviderResult",
    "GoogleGemmaProvider",
    "NoOpAIProvider",
    "get_ai_provider",
    "TranslationProvider",
    "TranslationResult",
    "LocalGlossaryTranslationProvider",
    "get_translation_provider",
    "NotificationProvider",
    "OutboxRecord",
    "OutboxStatus",
    "LocalOutboxNotificationProvider",
    "get_notification_provider",
    "MapLayerProvider",
    "LocalGeoJSONMapLayerProvider",
    "ElevationDataProvider",
    "ElevationSummary",
    "LocalBenchmarkElevationProvider",
    "SatelliteDataProvider",
    "SatelliteImageryStatus",
    "MODISNDVISatelliteProvider",
    "UnavailableSatelliteDataProvider",
    "parse_modis_ndvi_bundle",
    "ObjectStorageProvider",
    "ScientificStorageAdapter",
]
