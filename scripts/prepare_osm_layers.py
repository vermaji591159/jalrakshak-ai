"""Fetch and clip publicly licensed OpenStreetMap (ODbL 1.0) road and facility layers.

Usage: backend/venv/bin/python scripts/prepare_osm_layers.py

Produces strictly informational GeoJSON layers under backend/data/geoshield/<district>/:
  - osm_roads_major.geojson  (motorway/trunk/primary/secondary/tertiary + link roads)
  - osm_facilities.geojson   (hospital, clinic, school, college, community_centre, shelter)

All features carry:
  - community_mapped: true
  - verified: false (NOT treated as authoritative verified exposure inputs)
  - official_shelter: false (community tags are NOT official DM relief shelters)
  - passability_verified: false (mapped roads do NOT indicate flood passability or closures)

Requires shapely and httpx. Attribution: (c) OpenStreetMap contributors (ODbL 1.0).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from shapely.geometry import LineString, Point, mapping, shape

ROOT = Path(__file__).resolve().parents[1]
OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
)
OSM_LICENSE = "ODbL-1.0"
OSM_ATTRIBUTION = "© OpenStreetMap contributors (https://www.openstreetmap.org/copyright)"
ROAD_CLASSES = "motorway|trunk|primary|secondary|tertiary|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"
AMENITY_CLASSES = "hospital|clinic|school|college|community_centre|shelter"


def _load_boundary(district: str) -> Tuple[Any, Optional[str]]:
    path = ROOT / "backend" / "data" / "boundaries" / f"district-{district}.geojson"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("type") == "FeatureCollection":
        feat = payload["features"][0]
        geom = shape(feat["geometry"])
        src = (feat.get("properties") or {}).get("source")
    else:
        geom = shape(payload["geometry"])
        src = (payload.get("properties") or {}).get("source")
    if not geom.is_valid:
        raise ValueError(f"Invalid boundary polygon for {district}")
    return geom, src


def _query_overpass(query: str) -> Tuple[Dict[str, Any], str, str]:
    headers = {"User-Agent": "JalRakshak-GeoShield/1.0 (informational GIS inventory; contact: local-dev)"}
    last_err: Optional[Exception] = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            with httpx.Client(timeout=90.0, headers=headers) as client:
                resp = client.post(endpoint, data={"data": query})
            resp.raise_for_status()
            raw_bytes = resp.content
            digest = hashlib.sha256(raw_bytes).hexdigest()
            return json.loads(raw_bytes.decode("utf-8")), endpoint, digest
        except (httpx.HTTPError, ValueError) as exc:
            last_err = exc
            time.sleep(2.0)
    raise RuntimeError(f"All Overpass endpoints failed: {last_err}")


def _build_roads_geojson(
    district: str,
    district_geom: Any,
    boundary_source: Optional[str],
    bbox: Tuple[float, float, float, float],
) -> Dict[str, Any]:
    min_lng, min_lat, max_lng, max_lat = bbox
    query = (
        f"[out:json][timeout:60];"
        f'(way["highway"~"^({ROAD_CLASSES})$"]({min_lat:.5f},{min_lng:.5f},{max_lat:.5f},{max_lng:.5f}););'
        f"out geom;"
    )
    retrieved_at = datetime.now(timezone.utc).isoformat()
    payload, endpoint, digest = _query_overpass(query)

    features: List[Dict[str, Any]] = []
    class_counts: Dict[str, int] = {}
    for elem in payload.get("elements") or []:
        if elem.get("type") != "way":
            continue
        coords_raw = elem.get("geometry") or []
        if len(coords_raw) < 2:
            continue
        coords = [(float(pt["lon"]), float(pt["lat"])) for pt in coords_raw]
        line = LineString(coords)
        if not line.is_valid or line.is_empty:
            continue
        clipped = line.intersection(district_geom)
        if clipped.is_empty:
            continue
        if clipped.geom_type not in ("LineString", "MultiLineString"):
            continue
        tags = elem.get("tags") or {}
        hw = str(tags.get("highway") or "unknown")
        class_counts[hw] = class_counts.get(hw, 0) + 1
        props = {
            "asset_type": "road_segment",
            "osm_id": f"way/{elem.get('id')}",
            "highway": hw,
            "name": tags.get("name"),
            "ref": tags.get("ref"),
            "surface": tags.get("surface"),
            "community_mapped": True,
            "verified": False,
            "passability_verified": False,
            "closures_integrated": False,
            "source": f"OpenStreetMap via Overpass API ({endpoint})",
        }
        features.append({"type": "Feature", "geometry": mapping(clipped), "properties": props})

    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "synthetic": False,
        "layer_role": "informational_osm",
        "is_informational_only": True,
        "district_id": district,
        "source": f"OpenStreetMap Overpass API ({endpoint})",
        "license": OSM_LICENSE,
        "attribution": OSM_ATTRIBUTION,
        "retrieved_at": retrieved_at,
        "source_sha256": digest,
        "boundary_source": boundary_source,
        "query_filter": f'way["highway"~"^({ROAD_CLASSES})$"]',
        "feature_counts_by_class": dict(sorted(class_counts.items())),
        "coverage_limitation": (
            "Community-mapped major arterial/district roads only (motorway, trunk, primary, secondary, "
            "tertiary, and link segments). Excludes minor, unclassified, residential, service, and unpaved "
            "rural roads. Mapping completeness varies by locality. Does NOT represent verified road passability, "
            "elevation, bridge status, or live flood closures."
        ),
        "features": features,
    }


def _build_facilities_geojson(
    district: str,
    district_geom: Any,
    boundary_source: Optional[str],
    bbox: Tuple[float, float, float, float],
) -> Dict[str, Any]:
    min_lng, min_lat, max_lng, max_lat = bbox
    query = (
        f"[out:json][timeout:60];"
        f"("
        f'nwr["amenity"~"^({AMENITY_CLASSES})$"]({min_lat:.5f},{min_lng:.5f},{max_lat:.5f},{max_lng:.5f});'
        f'nwr["healthcare"~"^(hospital|clinic)$"]({min_lat:.5f},{min_lng:.5f},{max_lat:.5f},{max_lng:.5f});'
        f");"
        f"out center;"
    )
    retrieved_at = datetime.now(timezone.utc).isoformat()
    payload, endpoint, digest = _query_overpass(query)

    seen_ids = set()
    features: List[Dict[str, Any]] = []
    class_counts: Dict[str, int] = {}
    for elem in payload.get("elements") or []:
        etype = elem.get("type")
        eid = elem.get("id")
        osm_key = f"{etype}/{eid}"
        if osm_key in seen_ids:
            continue
        if etype == "node":
            lat, lng = elem.get("lat"), elem.get("lon")
        else:
            center = elem.get("center") or {}
            lat, lng = center.get("lat"), center.get("lon")
        if lat is None or lng is None:
            continue
        pt = Point(float(lng), float(lat))
        if not district_geom.contains(pt):
            continue
        seen_ids.add(osm_key)
        tags = elem.get("tags") or {}
        raw_cat = tags.get("amenity") or tags.get("healthcare") or "other"
        category = str(raw_cat).strip().lower()
        class_counts[category] = class_counts.get(category, 0) + 1
        props = {
            "asset_type": category,
            "osm_id": osm_key,
            "category": category,
            "name": tags.get("name"),
            "community_mapped": True,
            "verified": False,
            "official_shelter": False,
            "source": f"OpenStreetMap via Overpass API ({endpoint})",
        }
        features.append({"type": "Feature", "geometry": mapping(pt), "properties": props})

    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "synthetic": False,
        "layer_role": "informational_osm",
        "is_informational_only": True,
        "district_id": district,
        "source": f"OpenStreetMap Overpass API ({endpoint})",
        "license": OSM_LICENSE,
        "attribution": OSM_ATTRIBUTION,
        "retrieved_at": retrieved_at,
        "source_sha256": digest,
        "boundary_source": boundary_source,
        "query_filter": f'nwr["amenity"~"^({AMENITY_CLASSES})$"] | nwr["healthcare"~"^(hospital|clinic)$"]',
        "feature_counts_by_class": dict(sorted(class_counts.items())),
        "coverage_limitation": (
            "Community-mapped facilities represented as WGS84 point centroids (hospital, clinic, school, "
            "college, community_centre, shelter). Incomplete and unverified against official government "
            "registries; rural facilities are frequently under-mapped. Community-tagged 'shelter' or "
            "'community_centre' entries are NOT official District Magistrate relief shelters."
        ),
        "features": features,
    }


def main() -> int:
    for district in ("gorakhpur", "mahoba"):
        district_geom, boundary_source = _load_boundary(district)
        bbox = district_geom.bounds
        out_dir = ROOT / "backend" / "data" / "geoshield" / district
        out_dir.mkdir(parents=True, exist_ok=True)

        roads = _build_roads_geojson(district, district_geom, boundary_source, bbox)
        roads_path = out_dir / "osm_roads_major.geojson"
        roads_path.write_text(json.dumps(roads, separators=(",", ":")), encoding="utf-8")
        print(
            f"{district} roads: {len(roads['features'])} features, "
            f"bytes={roads_path.stat().st_size}, sha256={roads['source_sha256'][:12]}, "
            f"classes={roads['feature_counts_by_class']}"
        )

        # Be polite to public Overpass mirrors between queries
        time.sleep(2.0)

        facilities = _build_facilities_geojson(district, district_geom, boundary_source, bbox)
        fac_path = out_dir / "osm_facilities.geojson"
        fac_path.write_text(json.dumps(facilities, separators=(",", ":")), encoding="utf-8")
        print(
            f"{district} facilities: {len(facilities['features'])} features, "
            f"bytes={fac_path.stat().st_size}, sha256={facilities['source_sha256'][:12]}, "
            f"classes={facilities['feature_counts_by_class']}"
        )
        time.sleep(2.0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
