"""
JalRakshak GeoShield — Phase 6 Human Impact Service (Bounded Spatial Intersection)

Default behavior when optional local inputs are absent remains strictly 'data_unavailable'
with None for every numeric impact metric. When valid EPSG:4326 verified hazard footprints
and exposure layers are supplied under data/geoshield/<district>/, computes bounded
area-proportional / clipped exposure metrics using shapely + geographic area helper.
Never invents counts and never coerces invalid/missing values to zero.
"""

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, shape

from ..core.settings import AppSettings, get_settings
from ..schemas.geoshield import HumanImpactAssessment, InputGap
from .local_inputs import (
    line_length_km,
    load_json_file,
    load_verified_hazard_footprint,
    parse_utc_iso,
    polygon_area_ha,
    validate_crs_4326,
)

_DEFAULT_MISSING_DATASETS: Dict[str, InputGap] = {
    "population_zone": InputGap(
        input_id="population_grid_census",
        name="Census / WorldPop Population Distribution Grid",
        status="missing",
        impact="Affected population counts cannot be estimated without exposure data.",
    ),
    "household_cluster": InputGap(
        input_id="household_clusters",
        name="Verified Household Exposure Layer",
        status="missing",
        impact="Exposed household counts are unavailable.",
    ),
    "hospital": InputGap(
        input_id="critical_facilities_hospitals",
        name="Verified Hospitals Layer",
        status="missing",
        impact="Exposed healthcare facility counts are unavailable.",
    ),
    "school": InputGap(
        input_id="critical_facilities_schools",
        name="Verified Schools Layer",
        status="missing",
        impact="Exposed education facility counts are unavailable.",
    ),
    "road_segment": InputGap(
        input_id="transport_corridors",
        name="Verified Road & Rail Infrastructure Vector Layer",
        status="missing",
        impact="Exposed road length (km) cannot be computed.",
    ),
    "cropland": InputGap(
        input_id="land_cover_cropland",
        name="Seasonal Cropland Extent & Sowing Registry",
        status="missing",
        impact="Exposed cropland area (ha) cannot be computed.",
    ),
    "hazard_footprint": InputGap(
        input_id="validated_hazard_footprint",
        name="Validated Hazard Inundation / Drought Footprint Polygon",
        status="missing",
        impact="Spatial intersection between hazard extent and exposed assets cannot be performed.",
    ),
}

_EXPECTED_GEOM_TYPES: Dict[str, Tuple[type, ...]] = {
    "population_zone": (Polygon, MultiPolygon, Point),
    "household_cluster": (Polygon, MultiPolygon, Point),
    "hospital": (Point, Polygon, MultiPolygon),
    "school": (Point, Polygon, MultiPolygon),
    "road_segment": (LineString, MultiLineString),
    "cropland": (Polygon, MultiPolygon),
}


_WORLDPOP_META_CACHE: Dict[Tuple[str, int], Tuple[bool, Optional[str], Optional[str]]] = {}


def _inspect_worldpop_meta(worldpop_path: Path) -> Tuple[bool, Optional[str], Optional[str]]:
    """Validates top-level WorldPop GeoJSON presence/CRS/source with mtime caching."""
    if not worldpop_path.exists():
        return False, None, None
    try:
        stamp = (str(worldpop_path), worldpop_path.stat().st_mtime_ns)
    except OSError as exc:
        return False, None, f"{worldpop_path.name}: unable to stat ({exc})."
    cached = _WORLDPOP_META_CACHE.get(stamp)
    if cached is not None:
        return cached

    payload, err = load_json_file(worldpop_path, worldpop_path.name)
    if err or payload is None:
        res = (False, None, err or f"{worldpop_path.name}: unreadable.")
        _WORLDPOP_META_CACHE[stamp] = res
        return res
    crs_ok, crs_err = validate_crs_4326(payload, worldpop_path.name)
    if not crs_ok:
        res = (False, None, crs_err)
        _WORLDPOP_META_CACHE[stamp] = res
        return res
    features = payload.get("features") if payload.get("type") == "FeatureCollection" else None
    if not isinstance(features, list) or len(features) == 0:
        res = (False, None, f"{worldpop_path.name}: expected non-empty GeoJSON FeatureCollection.")
        _WORLDPOP_META_CACHE[stamp] = res
        return res
    raw_source = payload.get("source")
    source_name = raw_source.strip() if isinstance(raw_source, str) and raw_source.strip() else "WorldPop modeled population grid"
    res = (True, source_name, None)
    _WORLDPOP_META_CACHE[stamp] = res
    return res


def _parse_finite_non_negative(raw: Any) -> Optional[float]:
    """Parses a finite non-negative float; rejects bools, None, NaN, Inf, negatives, and bad strings."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or val < 0.0:
        return None
    return val


class HumanImpactService:
    """Computes bounded exposure from optional verified local GeoJSON layers, else data_unavailable."""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        local_inputs_dir: Optional[Path] = None,
    ):
        self._settings = settings or get_settings()
        self._local_inputs_dir = local_inputs_dir

    def _unavailable(
        self,
        clean_id: str,
        hazard: str,
        errors: List[str],
        unverified_excluded: int = 0,
        is_synthetic: bool = False,
        sources: Optional[List[str]] = None,
        worldpop_available: bool = False,
    ) -> HumanImpactAssessment:
        missing = [
            gap for key, gap in _DEFAULT_MISSING_DATASETS.items()
            if not (worldpop_available and key == "population_zone")
        ]
        disclaimer = (
            "Human impact estimates are unavailable because an independently validated, "
            "time-appropriate hazard footprint and/or verified exposure datasets are missing or invalid. "
            "No placeholder counts are generated."
        )
        if worldpop_available:
            disclaimer += (
                " A modeled WorldPop district population extract is present on disk, "
                "but it cannot be reported as affected population without an independently validated, "
                "time-appropriate hazard footprint."
            )
        return HumanImpactAssessment(
            location_id=clean_id,
            hazard=hazard,
            status="data_unavailable",
            data_mode="DATA_PENDING",
            affected_population=None,
            exposed_households=None,
            exposed_hospitals=None,
            exposed_schools=None,
            exposed_roads_km=None,
            exposed_cropland_ha=None,
            is_synthetic_input=is_synthetic,
            verified_features_used=0,
            unverified_features_excluded=unverified_excluded,
            data_sources_used=sources or [],
            validation_errors=errors,
            missing_datasets=missing,
            disclaimer=disclaimer,
        )

    def _accumulate_exposure_file(
        self,
        path: Path,
        footprint_geom: Any,
        seen_types: Set[str],
        sources: Set[str],
        errors: List[str],
        skip_population_if_seen: bool = False,
    ) -> Tuple[float, float, int, int, float, float, int, int, bool, bool]:
        """Loads and intersects one EPSG:4326 exposure GeoJSON file against footprint_geom."""
        pop_total = 0.0
        households_total = 0.0
        hospitals_count = 0
        schools_count = 0
        roads_km = 0.0
        cropland_ha = 0.0
        verified_used = 0
        unverified_excluded = 0
        is_synthetic = False
        used_any = False

        exposure_payload, exp_err = load_json_file(path, path.name)
        if exp_err or exposure_payload is None:
            errors.append(exp_err or f"{path.name}: unreadable.")
            return pop_total, households_total, hospitals_count, schools_count, roads_km, cropland_ha, verified_used, unverified_excluded, is_synthetic, used_any

        is_synthetic = bool(exposure_payload.get("synthetic", False))
        crs_ok, crs_err = validate_crs_4326(exposure_payload, path.name)
        if not crs_ok:
            if crs_err:
                errors.append(crs_err)
            return pop_total, households_total, hospitals_count, schools_count, roads_km, cropland_ha, verified_used, unverified_excluded, is_synthetic, used_any

        features = exposure_payload.get("features") if exposure_payload.get("type") == "FeatureCollection" else None
        if not isinstance(features, list):
            errors.append(f"{path.name}: expected GeoJSON FeatureCollection.")
            return pop_total, households_total, hospitals_count, schools_count, roads_km, cropland_ha, verified_used, unverified_excluded, is_synthetic, used_any

        for feat in features:
            if not isinstance(feat, dict):
                errors.append(f"{path.name}: non-object feature skipped.")
                continue
            props = feat.get("properties") or {}
            if not props.get("verified", False):
                unverified_excluded += 1
                continue
            asset_type = str(props.get("asset_type") or "").strip().lower()
            if asset_type not in _EXPECTED_GEOM_TYPES:
                continue
            if skip_population_if_seen and asset_type == "population_zone":
                continue

            raw_source = props.get("source")
            source_name = str(raw_source).strip() if isinstance(raw_source, str) else ""
            if not source_name:
                errors.append(f"{path.name}: unsourced feature skipped for asset_type='{asset_type}'.")
                continue

            raw_geom = feat.get("geometry")
            if not raw_geom:
                errors.append(f"{path.name}: missing geometry skipped for asset_type='{asset_type}'.")
                continue
            try:
                geom = shape(raw_geom)
            except Exception:
                errors.append(f"{path.name}: invalid geometry skipped for asset_type='{asset_type}'.")
                continue
            if geom.is_empty or not geom.is_valid:
                errors.append(f"{path.name}: invalid/empty geometry skipped for asset_type='{asset_type}'.")
                continue
            if not isinstance(geom, _EXPECTED_GEOM_TYPES[asset_type]):
                errors.append(
                    f"{path.name}: unexpected geometry '{geom.geom_type}' skipped for asset_type='{asset_type}'."
                )
                continue

            numeric_val: Optional[float] = None
            if asset_type == "population_zone":
                numeric_val = _parse_finite_non_negative(props.get("population"))
                if numeric_val is None:
                    errors.append(f"{path.name}: missing or invalid 'population' value skipped.")
                    continue
            elif asset_type == "household_cluster":
                numeric_val = _parse_finite_non_negative(props.get("households"))
                if numeric_val is None:
                    errors.append(f"{path.name}: missing or invalid 'households' value skipped.")
                    continue

            geom_area_ha: Optional[float] = None
            if asset_type in ("population_zone", "household_cluster") and isinstance(geom, (Polygon, MultiPolygon)):
                geom_area_ha = polygon_area_ha(geom)
                if geom_area_ha <= 0.0:
                    errors.append(f"{path.name}: zero-area polygon skipped for asset_type='{asset_type}'.")
                    continue

            seen_types.add(asset_type)
            verified_used += 1
            used_any = True
            sources.add(source_name)

            inter = geom.intersection(footprint_geom)
            if inter.is_empty:
                continue

            if asset_type == "population_zone" and numeric_val is not None:
                if isinstance(geom, (Polygon, MultiPolygon)) and geom_area_ha and geom_area_ha > 0.0:
                    pop_total += numeric_val * min(1.0, polygon_area_ha(inter) / geom_area_ha)
                elif isinstance(geom, Point):
                    pop_total += numeric_val
            elif asset_type == "household_cluster" and numeric_val is not None:
                if isinstance(geom, (Polygon, MultiPolygon)) and geom_area_ha and geom_area_ha > 0.0:
                    households_total += numeric_val * min(1.0, polygon_area_ha(inter) / geom_area_ha)
                elif isinstance(geom, Point):
                    households_total += numeric_val
            elif asset_type == "hospital":
                hospitals_count += 1
            elif asset_type == "school":
                schools_count += 1
            elif asset_type == "road_segment" and isinstance(inter, (LineString, MultiLineString)):
                roads_km += line_length_km(inter)
            elif asset_type == "cropland" and isinstance(inter, (Polygon, MultiPolygon)):
                cropland_ha += polygon_area_ha(inter)

        return pop_total, households_total, hospitals_count, schools_count, roads_km, cropland_ha, verified_used, unverified_excluded, is_synthetic, used_any

    def assess(
        self,
        location: str,
        hazard: str = "flood",
        as_of: Optional[str] = None,
    ) -> HumanImpactAssessment:
        clean_id = location.strip().lower().replace("district-", "")
        clean_hazard = hazard.strip().lower()
        base_dir = (self._local_inputs_dir or (self._settings.data_dir / "geoshield")) / clean_id
        footprint_path = base_dir / f"hazard_footprint_{clean_hazard}.geojson"
        exposure_path = base_dir / "exposure_assets.geojson"
        worldpop_path = base_dir / "worldpop_population.geojson"

        errors: List[str] = []
        sources: Set[str] = set()

        as_of_dt = None
        if as_of is not None and as_of.strip():
            as_of_dt = parse_utc_iso(as_of)
            if as_of_dt is None:
                errors.append(f"Invalid as_of UTC ISO-8601 timestamp: '{as_of}'.")
                return self._unavailable(clean_id, clean_hazard, errors)

        worldpop_valid, worldpop_source, worldpop_err = _inspect_worldpop_meta(worldpop_path)
        if worldpop_err:
            errors.append(worldpop_err)
        if worldpop_valid and worldpop_source:
            sources.add(worldpop_source)

        footprint_geom, fp_meta = load_verified_hazard_footprint(
            footprint_path,
            expected_hazard=clean_hazard,
            require_independent_validation=True,
            as_of=as_of_dt,
        )
        errors.extend(fp_meta["errors"])
        unverified_excluded = int(fp_meta["unverified_features_excluded"])
        sources.update(fp_meta["sources"])
        is_synthetic = bool(fp_meta["is_synthetic"])

        if footprint_geom is None or (not exposure_path.exists() and not worldpop_valid):
            return self._unavailable(
                clean_id=clean_id,
                hazard=clean_hazard,
                errors=errors,
                unverified_excluded=unverified_excluded,
                is_synthetic=is_synthetic,
                sources=sorted(sources),
                worldpop_available=worldpop_valid,
            )

        seen_types: Set[str] = set()
        pop_total = 0.0
        households_total = 0.0
        hospitals_count = 0
        schools_count = 0
        roads_km = 0.0
        cropland_ha = 0.0
        verified_used = 0
        worldpop_used = False

        if exposure_path.exists():
            pt, ht, hc, sc, rk, ch, vu, ue, syn, _ = self._accumulate_exposure_file(
                exposure_path, footprint_geom, seen_types, sources, errors
            )
            pop_total += pt
            households_total += ht
            hospitals_count += hc
            schools_count += sc
            roads_km += rk
            cropland_ha += ch
            verified_used += vu
            unverified_excluded += ue
            is_synthetic = is_synthetic or syn

        if worldpop_valid and "population_zone" not in seen_types:
            pt, ht, hc, sc, rk, ch, vu, ue, syn, used_wp = self._accumulate_exposure_file(
                worldpop_path, footprint_geom, seen_types, sources, errors
            )
            pop_total += pt
            households_total += ht
            hospitals_count += hc
            schools_count += sc
            roads_km += rk
            cropland_ha += ch
            verified_used += vu
            unverified_excluded += ue
            is_synthetic = is_synthetic or syn
            worldpop_used = used_wp and ("population_zone" in seen_types)

        if verified_used == 0:
            return self._unavailable(
                clean_id,
                clean_hazard,
                errors,
                unverified_excluded,
                is_synthetic,
                sorted(sources),
                worldpop_available=worldpop_valid,
            )

        required_types = ("population_zone", "household_cluster", "hospital", "school", "road_segment", "cropland")
        missing = [_DEFAULT_MISSING_DATASETS[t] for t in required_types if t not in seen_types]
        status = "available" if not missing else "partial"

        return HumanImpactAssessment(
            location_id=clean_id,
            hazard=clean_hazard,
            status=status,
            data_mode="DEMONSTRATION" if is_synthetic else ("MODEL_DERIVED" if worldpop_used else "CACHED_VERIFIED"),
            affected_population=int(round(pop_total)) if "population_zone" in seen_types else None,
            exposed_households=int(round(households_total)) if "household_cluster" in seen_types else None,
            exposed_hospitals=hospitals_count if "hospital" in seen_types else None,
            exposed_schools=schools_count if "school" in seen_types else None,
            exposed_roads_km=round(roads_km, 2) if "road_segment" in seen_types else None,
            exposed_cropland_ha=round(cropland_ha, 2) if "cropland" in seen_types else None,
            is_synthetic_input=is_synthetic,
            verified_features_used=verified_used,
            unverified_features_excluded=unverified_excluded,
            data_sources_used=sorted(sources),
            validation_errors=errors,
            missing_datasets=missing,
            disclaimer=(
                "Bounded exposure computed from supplied local EPSG:4326 layers only using geographic area ratios "
                "and an independently validated, time-appropriate hazard footprint. "
                + ("SYNTHETIC TEST INPUT — NOT REAL DISTRICT DATA. " if is_synthetic else "")
                + ("WorldPop population is modeled and spatially allocated (not a census count). " if worldpop_used else "")
                + "Does not substitute for official field loss surveys."
            ),
        )
