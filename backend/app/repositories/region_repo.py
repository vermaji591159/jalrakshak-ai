"""
JalRakshak GeoShield — Concrete Region Repository (Phase 1B)
"""

from typing import List, Optional

from sqlalchemy.orm import Session

from ..schemas.regions import RegionDetailResponse, RegionSummary
from ..services.region_service import RegionService


class DefaultRegionRepository:
    """Delegates cleanly to existing RegionService (DB when connected, built-in hierarchy fallback)."""

    def __init__(self, db: Optional[Session] = None):
        self._db = db

    def list_regions(
        self,
        region_type: Optional[str] = None,
        parent_id: Optional[str] = None,
        state: Optional[str] = None,
        hazard_type: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> List[RegionSummary]:
        return RegionService.list_regions(
            db=self._db,
            region_type=region_type,
            parent_id=parent_id,
            state=state,
            hazard_type=hazard_type,
            is_active=is_active,
        )

    def get_region(self, identifier: str) -> Optional[RegionDetailResponse]:
        return RegionService.get_region_by_identifier(identifier, db=self._db)
