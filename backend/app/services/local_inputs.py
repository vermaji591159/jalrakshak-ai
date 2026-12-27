"""
JalRakshak GeoShield — Shared Local Input Validation & Geometry Helpers (Phases 5–7)

Uses existing stdlib + shapely dependencies only.
Never silently reprojects unknown/incompatible CRS or repairs invalid polygons.
"""

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from shapely.geometry import LineString, MultiLineString, MultiPolygon, Polygon, shape
from shapely.ops import unary_union

SUPPORTED_CRS = {"EPSG:4326", "OGC:CRS84", "URN:OGC:DEF:CRS:OGC:1.3:CRS84", "URN:OGC:DEF:CRS:EPSG::4326"}
EARTH_RADIUS_KM = 6371.0088


def extract_crs_name(payload: Dict[str, Any]) -> str:
    """Extracts declared CRS string from GeoJSON or custom JSON payload; defaults to EPSG:4326 when omitted."""
    raw = payload.get("crs")
    if raw is None:
        return "EPSG:4326"
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, dict):
        props = raw.get("properties")
        if isinstance(props, dict) and isinstance(props.get("name"), str):
            return props["name"].strip()
    return str(raw).strip()


def validate_crs_4326(payload: Dict[str, Any], label: str) -> Tuple[bool, Optional[str]]:
    """Returns (is_valid, error_message)."""
    crs_name = extract_crs_name(payload)
    if crs_name.upper() in SUPPORTED_CRS:
        return True, None
    return False, f"{label}: incompatible CRS '{crs_name}' (only EPSG:4326 / WGS84 is supported without reprojection)."


def load_json_file(path: Path, label: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"{label}: failed to parse JSON ({exc})."
    if not isinstance(data, dict):
        return None, f"{label}: top-level JSON payload must be an object."
    return data, None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two WGS84 points in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def line_length_km(geom) -> float:
    """Approximates LineString / MultiLineString length in km from WGS84 coordinates."""
    if isinstance(geom, LineString):
        coords = list(geom.coords)
        return sum(
            haversine_km(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
            for i in range(len(coords) - 1)
        )
    if isinstance(geom, MultiLineString):
        return sum(line_length_km(part) for part in geom.geoms)
    return 0.0


def polygon_area_ha(geom) -> float:
    """
    Approximates Polygon / MultiPolygon area in hectares using local equirectangular
    scaling centered on the geometry centroid (suitable for district-scale bounds).
    """
    if geom is None or geom.is_empty:
        return 0.0
    if isinstance(geom, MultiPolygon):
        return sum(polygon_area_ha(part) for part in geom.geoms)
    if not isinstance(geom, Polygon):
        return 0.0

    centroid_lat = geom.centroid.y
    km_per_deg_lat = 111.13292
    km_per_deg_lng = max(0.001, 111.41284 * math.cos(math.radians(centroid_lat)))

    def _ring_area_km2(coords) -> float:
        pts = [(lng * km_per_deg_lng, lat * km_per_deg_lat) for lng, lat in coords]
        total = 0.0
        for i in range(len(pts) - 1):
            total += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
        return abs(total) * 0.5

    area_km2 = _ring_area_km2(geom.exterior.coords)
    for interior in geom.interiors:
        area_km2 -= _ring_area_km2(interior.coords)
    return max(0.0, area_km2 * 100.0)


def parse_utc_iso(raw: Any) -> Optional[datetime]:
    """Parses ISO-8601 date/datetime string into timezone-aware UTC datetime."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def load_verified_hazard_footprint(
    footprint_path: Path,
    expected_hazard: str,
    require_independent_validation: bool = False,
    as_of: Optional[datetime] = None,
) -> Tuple[Optional[Any], Dict[str, Any]]:
    """
    Loads and validates a local polygon hazard footprint GeoJSON file.
    When require_independent_validation=True (Phase 6 exposure calculation):
      - requires explicit independently_validated=true (or validation_status='independently_validated')
      - requires non-empty source string
      - requires valid_from and valid_to ISO UTC bounds enclosing as_of (default current UTC time)
    Returns (union_geometry_or_none, metadata_dict).
    """
    eval_dt = as_of or datetime.now(timezone.utc)
    if eval_dt.tzinfo is None:
        eval_dt = eval_dt.replace(tzinfo=timezone.utc)
    else:
        eval_dt = eval_dt.astimezone(timezone.utc)

    meta: Dict[str, Any] = {
        "exists": footprint_path.exists(),
        "is_synthetic": False,
        "verified_features_used": 0,
        "unverified_features_excluded": 0,
        "invalid_geometries_excluded": 0,
        "unvalidated_or_expired_excluded": 0,
        "sources": set(),
        "errors": [],
    }
    if not footprint_path.exists():
        return None, meta

    payload, err = load_json_file(footprint_path, footprint_path.name)
    if err or payload is None:
        meta["errors"].append(err or f"{footprint_path.name}: unreadable.")
        return None, meta

    meta["is_synthetic"] = bool(payload.get("synthetic", False))
    crs_ok, crs_err = validate_crs_4326(payload, footprint_path.name)
    if not crs_ok:
        meta["errors"].append(crs_err)
        return None, meta

    features = payload.get("features") if payload.get("type") == "FeatureCollection" else None
    if not isinstance(features, list):
        meta["errors"].append(f"{footprint_path.name}: expected GeoJSON FeatureCollection.")
        return None, meta

    valid_polys: List[Any] = []
    for feat in features:
        props = feat.get("properties") or {}
        if not props.get("verified", False):
            meta["unverified_features_excluded"] += 1
            continue
        feat_hazard = str(props.get("hazard") or expected_hazard).lower().strip()
        if feat_hazard != expected_hazard.lower().strip():
            continue

        raw_source = props.get("source")
        source_name = raw_source.strip() if isinstance(raw_source, str) else ""

        if require_independent_validation:
            is_indep = (
                props.get("independently_validated") is True
                or str(props.get("validation_status") or "").strip().lower() == "independently_validated"
            )
            if not is_indep:
                meta["unvalidated_or_expired_excluded"] += 1
                meta["errors"].append(
                    f"{footprint_path.name}: footprint excluded — independent validation not declared."
                )
                continue
            if not source_name:
                meta["unvalidated_or_expired_excluded"] += 1
                meta["errors"].append(
                    f"{footprint_path.name}: footprint excluded — missing explicit source provenance."
                )
                continue

        vf_raw = props.get("valid_from")
        vt_raw = props.get("valid_to")
        if require_independent_validation or vf_raw is not None or vt_raw is not None:
            vf_dt = parse_utc_iso(vf_raw)
            vt_dt = parse_utc_iso(vt_raw)
            if vf_dt is None or vt_dt is None or vt_dt < vf_dt:
                meta["unvalidated_or_expired_excluded"] += 1
                meta["errors"].append(
                    f"{footprint_path.name}: footprint excluded — valid_from/valid_to UTC window missing or invalid."
                )
                continue
            if not (vf_dt <= eval_dt <= vt_dt):
                meta["unvalidated_or_expired_excluded"] += 1
                meta["errors"].append(
                    f"{footprint_path.name}: footprint excluded — validity window "
                    f"[{vf_dt.isoformat()} .. {vt_dt.isoformat()}] does not cover {eval_dt.isoformat()}."
                )
                continue

        raw_geom = feat.get("geometry")
        if not raw_geom:
            meta["invalid_geometries_excluded"] += 1
            continue
        try:
            geom = shape(raw_geom)
        except Exception:
            meta["invalid_geometries_excluded"] += 1
            continue
        if geom.is_empty or not isinstance(geom, (Polygon, MultiPolygon)) or not geom.is_valid:
            meta["invalid_geometries_excluded"] += 1
            meta["errors"].append(f"{footprint_path.name}: invalid or non-polygon geometry excluded.")
            continue
        valid_polys.append(geom)
        meta["verified_features_used"] += 1
        if source_name:
            meta["sources"].add(source_name)

    if not valid_polys:
        return None, meta

    return unary_union(valid_polys), meta
