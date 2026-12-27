"""
JalRakshak GeoShield — Phase 5 GIS Boundary & Local Input Inventory Service

Inspects actual GeoJSON boundary files on disk plus optional local GeoShield input
layers under data/geoshield/<district>/ (validating EPSG:4326 CRS strictly).
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..core.settings import AppSettings, get_settings
from ..schemas.geoshield import GISBoundaryLayerSummary, GISCatalogReport, InputGap
from .local_inputs import extract_crs_name, validate_crs_4326

_MISSING_GIS_LAYERS: List[InputGap] = [
    InputGap(
        input_id="srtm_dem_raster",
        name="Raw SRTM 30m Elevation GeoTIFF Raster",
        status="missing",
        impact="Full raster slope/flow-accumulation/TWI analysis is not available locally; only static summary benchmarks exist.",
    ),
    InputGap(
        input_id="inundation_polygons",
        name="Validated Flood Inundation Extent Polygons",
        status="missing",
        impact="Hazard-exposed polygon overlays cannot be rendered on the GIS map.",
    ),
    InputGap(
        input_id="road_network_graph",
        name="Verified Road Network & Bridge Closure Graph",
        status="missing",
        impact="Network routing and candidate pathfinding are unavailable.",
    ),
    InputGap(
        input_id="candidate_district_polygons",
        name="Administrative Polygons for Non-Pilot Districts",
        status="missing",
        impact="Only pilot district GeoJSON boundaries exist locally; other districts use centroid points only.",
    ),
]


def _update_bbox(bbox: List[float], coords) -> None:
    if not isinstance(coords, (list, tuple)) or len(coords) == 0:
        return
    if isinstance(coords[0], (int, float)) and len(coords) >= 2:
        lng, lat = float(coords[0]), float(coords[1])
        bbox[0] = min(bbox[0], lng)
        bbox[1] = min(bbox[1], lat)
        bbox[2] = max(bbox[2], lng)
        bbox[3] = max(bbox[3], lat)
        return
    for item in coords:
        _update_bbox(bbox, item)


def _summarize_geojson(geojson_obj: dict) -> Tuple[int, List[str], Optional[Dict[str, float]]]:
    features = []
    if geojson_obj.get("type") == "FeatureCollection":
        features = geojson_obj.get("features") or []
    elif geojson_obj.get("type") == "Feature":
        features = [geojson_obj]
    elif "coordinates" in geojson_obj:
        features = [{"geometry": geojson_obj}]

    geom_types = set()
    bbox = [float("inf"), float("inf"), float("-inf"), float("-inf")]
    for feat in features:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        if gtype:
            geom_types.add(str(gtype))
        _update_bbox(bbox, geom.get("coordinates"))

    bbox_dict = None
    if bbox[0] != float("inf"):
        bbox_dict = {
            "min_lng": round(bbox[0], 5),
            "min_lat": round(bbox[1], 5),
            "max_lng": round(bbox[2], 5),
            "max_lat": round(bbox[3], 5),
        }
    return len(features), sorted(geom_types), bbox_dict


class GISCatalogService:
    """Reports real GeoJSON boundary assets and optional local GeoShield layers on disk."""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        local_inputs_dir: Optional[Path] = None,
    ):
        self._settings = settings or get_settings()
        self._local_inputs_dir = local_inputs_dir

    def build_catalog(self) -> GISCatalogReport:
        boundaries_dir = self._settings.data_dir / "boundaries"
        local_dir = self._local_inputs_dir or (self._settings.data_dir / "geoshield")

        layers: List[GISBoundaryLayerSummary] = []
        local_layers: List[GISBoundaryLayerSummary] = []
        validation_errors: List[str] = []

        if boundaries_dir.exists():
            for path in sorted(boundaries_dir.glob("*.geojson")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    count, geom_types, bbox_dict = _summarize_geojson(raw)
                except (OSError, ValueError, TypeError) as exc:
                    validation_errors.append(f"{path.name}: failed to parse ({exc}).")
                    continue
                is_poly = any("Polygon" in gt for gt in geom_types)
                district_id = path.stem.replace("district-", "")
                layers.append(
                    GISBoundaryLayerSummary(
                        layer_id=path.stem,
                        district_id=district_id,
                        filename=path.name,
                        crs=extract_crs_name(raw),
                        feature_count=count,
                        geometry_types=geom_types,
                        bbox=bbox_dict,
                        size_bytes=path.stat().st_size,
                        is_polygon_available=is_poly,
                        layer_role="boundary",
                        is_informational_only=False,
                        source=(raw.get("properties") or {}).get("source") if isinstance(raw.get("properties"), dict) else None,
                    )
                )

        if local_dir.exists():
            for path in sorted(local_dir.glob("*/*.geojson")):
                district_id = path.parent.name
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError) as exc:
                    validation_errors.append(f"{district_id}/{path.name}: failed to parse ({exc}).")
                    continue
                crs_ok, crs_err = validate_crs_4326(raw, f"{district_id}/{path.name}")
                if not crs_ok:
                    if crs_err:
                        validation_errors.append(crs_err)
                    continue
                count, geom_types, bbox_dict = _summarize_geojson(raw)
                stem_lower = path.stem.lower()
                raw_role = raw.get("layer_role")
                if isinstance(raw_role, str) and raw_role.strip():
                    layer_role = raw_role.strip()
                elif stem_lower.startswith("osm_"):
                    layer_role = "informational_osm"
                elif stem_lower == "worldpop_population":
                    layer_role = "modeled_population"
                else:
                    layer_role = "verified_local_input"
                is_info_only = bool(
                    raw.get("is_informational_only", False)
                    or layer_role in ("informational_osm", "modeled_population")
                )
                class_counts = raw.get("feature_counts_by_class")
                local_layers.append(
                    GISBoundaryLayerSummary(
                        layer_id=f"{district_id}:{path.stem}",
                        district_id=district_id,
                        filename=f"{district_id}/{path.name}",
                        crs="EPSG:4326",
                        feature_count=count,
                        geometry_types=geom_types,
                        bbox=bbox_dict,
                        size_bytes=path.stat().st_size,
                        is_polygon_available=any("Polygon" in gt for gt in geom_types),
                        layer_role=layer_role,
                        is_informational_only=is_info_only,
                        license=raw.get("license") if isinstance(raw.get("license"), str) else None,
                        attribution=raw.get("attribution") if isinstance(raw.get("attribution"), str) else None,
                        source=raw.get("source") if isinstance(raw.get("source"), str) else None,
                        retrieved_at=raw.get("retrieved_at") if isinstance(raw.get("retrieved_at"), str) else None,
                        source_sha256=raw.get("source_sha256") if isinstance(raw.get("source_sha256"), str) else None,
                        feature_counts_by_class=class_counts if isinstance(class_counts, dict) else None,
                        coverage_limitation=raw.get("coverage_limitation") if isinstance(raw.get("coverage_limitation"), str) else (
                            "Modeled WorldPop 2025 population grid; not a census count or affected population."
                            if layer_role == "modeled_population"
                            else None
                        ),
                    )
                )

        missing = list(_MISSING_GIS_LAYERS)
        if any("hazard_footprint_" in l.filename for l in local_layers):
            missing = [m for m in missing if m.input_id != "inundation_polygons"]
        if local_dir.exists() and any(local_dir.glob("*/road_graph.json")):
            missing = [m for m in missing if m.input_id != "road_network_graph"]

        return GISCatalogReport(
            generated_at=datetime.now(timezone.utc).isoformat(),
            crs="EPSG:4326",
            boundary_layers=layers,
            local_input_layers=local_layers,
            validation_errors=validation_errors,
            missing_layers=missing,
            disclaimer=(
                "Only verified local GeoJSON files on disk are listed. Community-mapped OpenStreetMap "
                "(ODbL 1.0) road and facility layers are strictly informational inventory: they do NOT "
                "represent official relief shelters, verified exposure inputs, or passable routing graphs. "
                "The legacy /api/v1/map/layers endpoint continues returning WGS84 centroid coordinates."
            ),
        )
