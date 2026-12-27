# JalRakshak GeoShield — Optional Local Input Contracts (Phases 5–7)

All local input files are **optional** and **absent by default**. When absent, GeoShield endpoints return their honest `data_unavailable` / `unavailable` defaults with zero fabricated counts, shelters, or routes.

Directory layout (per district slug, e.g. `gorakhpur`, `mahoba`):
```text
backend/data/geoshield/<district_id>/
  hazard_footprint_<hazard>.geojson   # e.g. hazard_footprint_flood.geojson
  exposure_assets.geojson             # population, households, hospitals, schools, roads, cropland
  shelters.json                       # verified relief shelter registry
  road_graph.json                     # verified road network graph for non-operational candidate paths
```

---

## Common Rules
- **Coordinate Reference System (CRS)**: Only **`EPSG:4326`** (WGS84 `[lng, lat]`) is accepted. Files declaring any other CRS (e.g. `EPSG:3857`, `EPSG:32644`) are explicitly rejected and reported in `validation_errors`.
- **Verification & Independent Validation Flags**: Every feature/shelter/node/edge must carry `"verified": true` to participate in exposure totals or route candidates. For Phase 6 human-impact exposure calculations, hazard footprint features must additionally declare `"independently_validated": true` (or `"validation_status": "independently_validated"`), a non-empty `"source"`, and valid UTC ISO-8601 `"valid_from"` / `"valid_to"` bounds enclosing the evaluated `"as_of"` timestamp (default: current UTC time). Records failing these checks are excluded and tallied in `unverified_*_excluded` / `validation_errors`.
- **Synthetic Test Data**: Any synthetic dataset may set `"synthetic": true` at the top level so outputs clearly propagate `"is_synthetic_input": true`.
- **No Safety / Official Claims**: Computed candidate routes always set `"is_operational_route": false` and `"closures_integrated": false`.

---

## 1. Validated Polygon Hazard Footprint (`hazard_footprint_<hazard>.geojson`)
GeoJSON `FeatureCollection` containing `Polygon` or `MultiPolygon` features:
```json
{
  "type": "FeatureCollection",
  "crs": { "type": "name", "properties": { "name": "EPSG:4326" } },
  "synthetic": true,
  "features": [
    {
      "type": "Feature",
      "properties": {
        "hazard": "flood",
        "verified": true,
        "independently_validated": true,
        "source": "Example validated footprint source",
        "valid_from": "2026-10-28T00:00:00Z",
        "valid_to": "2026-10-29T23:59:59Z"
      },
      "geometry": { "type": "Polygon", "coordinates": [...] }
    }
  ]
}
```
Invalid geometries (`!geom.is_valid`) are rejected explicitly without silent distortion.

Optional API query parameter:
- `as_of`: UTC ISO-8601 date or datetime string (e.g. `2026-10-28T12:00:00Z`) supported on `GET /api/v1/geoshield/impact/{location}` and `GET /api/v1/geoshield/evacuation/{location}` to evaluate hazard footprint validity windows deterministically. Malformed `as_of` values return `data_unavailable` / `unavailable` with an explicit validation error.

---

## 2. Population & Exposure Assets (`exposure_assets.geojson`)
GeoJSON `FeatureCollection` where each feature specifies:
- `asset_type`: `"population_zone" | "household_cluster" | "hospital" | "school" | "road_segment" | "cropland"`
- `verified`: `true | false`
- `source`: string
- Type-specific attributes:
  - `population_zone`: `population` (non-negative number). Polygons use area-proportional intersection; Points count in full when inside/on footprint.
  - `household_cluster`: `households` (non-negative number). Same area-proportional/point rule.
  - `hospital` / `school`: counted when intersecting the verified hazard footprint.
  - `road_segment`: `LineString` / `MultiLineString`; clipped intersection length calculated via haversine formula (`km`).
  - `cropland`: `Polygon` / `MultiPolygon`; clipped intersection area calculated using local equirectangular metric scaling (`hectares`).

---

## 3. Verified Shelter Registry (`shelters.json`)
```json
{
  "crs": "EPSG:4326",
  "source": "Official District Relief Registry",
  "synthetic": false,
  "shelters": [
    {
      "shelter_id": "sh-01",
      "name": "Shelter Name",
      "latitude": 26.78,
      "longitude": 83.40,
      "capacity": 250,
      "source": "Official Registry Ref",
      "verified": true
    }
  ]
}
```

---

## 4. Road Graph (`road_graph.json`)
```json
{
  "crs": "EPSG:4326",
  "source": "Verified Local Road Graph",
  "synthetic": false,
  "nodes": [
    { "node_id": "n1", "latitude": 26.76, "longitude": 83.37, "verified": true }
  ],
  "edges": [
    {
      "edge_id": "e1",
      "from_node": "n1",
      "to_node": "n2",
      "distance_km": 2.4,
      "verified": true,
      "closed": false,
      "bidirectional": true
    }
  ]
}
```
Closed edges (`closed: true`), unverified edges (`verified !== true`), and edges whose straight-line segment intersects a verified local hazard footprint are excluded before Dijkstra shortest-path candidate generation.

Routing safety constraints:
- An explicit verified `origin_node_id` query parameter is required; no arbitrary default node is chosen.
- Verified shelters farther than `1.0 km` from the nearest verified road node are NOT snapped and produce no candidate route.
- If no verified local hazard footprint is present, `missing_inputs` explicitly reports `hazard_footprint_exclusion` and the disclaimer discloses that flood-edge exclusion was not performed.
