"""
JalRakshak GeoShield — Repository Exports
"""

from .protocols import PrecipitationRepository, RegionRepository
from .region_repo import DefaultRegionRepository
from .precipitation_repo import DefaultPrecipitationRepository

__all__ = [
    "RegionRepository",
    "PrecipitationRepository",
    "DefaultRegionRepository",
    "DefaultPrecipitationRepository",
]
