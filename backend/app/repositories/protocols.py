"""
JalRakshak GeoShield — Repository Protocols (Phase 1B)
"""

from typing import List, Optional, Protocol, runtime_checkable

from ..schemas.rainfall import RainfallDatasetResult
from ..schemas.regions import RegionDetailResponse, RegionSummary


@runtime_checkable
class RegionRepository(Protocol):
    """Abstraction over administrative region hierarchy storage."""

    def list_regions(
        self,
        region_type: Optional[str] = None,
        parent_id: Optional[str] = None,
        state: Optional[str] = None,
        hazard_type: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> List[RegionSummary]:
        ...

    def get_region(self, identifier: str) -> Optional[RegionDetailResponse]:
        ...


@runtime_checkable
class PrecipitationRepository(Protocol):
    """Abstraction over daily precipitation series persistence."""

    def get_daily_series(
        self,
        district_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        mode: str = "verified",
    ) -> RainfallDatasetResult:
        ...
