# Real data integration

## Connected sources

WorldPop R2024B v1 provides 2025 constrained, UN-adjusted modeled population counts on a 30 arc-second grid. The included pilot extracts cover the existing mapped Gorakhpur and Mahoba boundaries. They are estimates, not current census counts or numbers of people affected by a hazard.

Source: https://data.worldpop.org/GIS/Population/Global_2015_2030/R2024B/2025/IND/v1/1km_ua/constrained/ind_pop_2025_CN_1km_R2024B_UA_v1.tif

Dataset information: https://stac.worldpop.org/collections/IND/Population

SHA-256: b57caf2949106743a5f49bb315b63733f4e5a9dc9080dffc58ced8c0aba3acae

The preparation script clips grid cells to existing mapped district boundaries and allocates boundary cells in proportion to their planar area. The result depends on the boundary and WorldPop model. The feature verification flag denotes pipeline-checked provenance, and does not establish ground truth. Source and hash are retained in each extract. Rebuild with rasterio and shapely installed using `python scripts/prepare_worldpop.py /path/to/india_population.tif`.

Open-Meteo provides hourly soil moisture model estimates at the registered district representative point, across five depth intervals (`m³/m³`). Requests are made on demand and successful results cached for 15 minutes (`GET /api/v1/geoshield/soil/{location}`). These estimates are not in-situ ground measurements or an agricultural drought declaration. The provider may be unavailable or impose usage limits. Check its terms before production or commercial use.

Documentation: https://open-meteo.com/en/docs

Open-Meteo Flood API (GloFAS v4) provides daily global gridded modeled river discharge estimates (`river_discharge`, `river_discharge_mean`, `river_discharge_max`, `river_discharge_min` in `m³/s`) at the nearest ~0.05° (~5 km) GloFAS grid cell for the district representative coordinates (`GET /api/v1/geoshield/hydrology/{location}`). Requests are free, unauthenticated, request-triggered, and successful results are cached for 15 minutes. Stale records (> 3 days old), future dates, booleans, negative values, and NaN/Inf values are rejected or preserved as `null`. Provider-reported `daily_units` are checked against `m³/s`, and the actual returned grid cell coordinates and elevation (`grid_latitude`, `grid_longitude`, `grid_elevation_m`) are returned alongside the requested district centroid. Offline or upstream failures return `status: "unavailable"`. These estimates are strictly **non-official** (`is_official_gauge: false`) and are NOT Central Water Commission (CWC) gauge stages, embankment warnings, or inundation depths.

**Live verification evidence (2026-12-27 UTC):**
- `gorakhpur` (requested `26.7606, 83.3732`): HTTP `200`, returned snapped cell `26.775002, 83.375` (`83.0 m`), `river_discharge: 0.41 m³/s` (`max: 0.43 m³/s`) for `2026-12-27` — reflects a small local grid cell, NOT the main Rapti river channel.
- `mahoba` (requested `25.2953, 79.863`): HTTP `200`, returned snapped cell `25.275002, 79.875` (`203.0 m`), `river_discharge: 0.18 m³/s` for `2026-12-27` — likewise a small local grid cell, NOT a gauged river channel.
- Both `cell_selection=land` and `cell_selection=nearest` return the same snapped cell; `cell_selection=river` is rejected by Open-Meteo Flood API with HTTP `400`.
- Open-Meteo soil moisture (`api.open-meteo.com/v1/forecast`) also snaps to a nearby model grid cell (`gorakhpur`: `26.74868, 83.32964`, `83.0 m`; `mahoba`: `25.272406, 79.88108`, `203.0 m`, `hourly_units: m³/m³`). Both connectors now expose `grid_latitude`, `grid_longitude`, and `grid_elevation_m` and reject unit mismatches.

Documentation: https://open-meteo.com/en/docs/flood-api

### ORNL DAAC MODIS `MOD13Q1` Representative-Point NDVI (Satellite)

Free, public, unauthenticated vegetation composite API behind https://modis.ornl.gov/rst/globalsubset_ui/ (`GET /api/v1/geoshield/satellite/{location}` via `MODISNDVISatelliteProvider`). Requests are on-demand, cached for 1 hour (`MODIS_CACHE_TTL_SECONDS = 3600`), and strictly quality-gated:
- Documented `MOD13Q1` metadata: `250m_16_days_NDVI` scale factor `0.0001`, fill value `-3000`, valid range `-2000..10000`, cellsize `231.66 m`.
- Quality bands fetched concurrently: `250m_16_days_pixel_reliability` (`0=good`, `1=marginal`, `2=snow/ice`, `3=cloudy`, `-1=fill`) and `250m_16_days_VI_Quality` (bits `0–1` `MODLAND QA`: `0=good`, `1=check other QA`, `2=cloudy`, `3=not produced`).
- Cloudy/snow/not-produced pixels are excluded (`status="low_quality_excluded"`, `ndvi_value=null`); fill/out-of-range values return `status="unavailable"`.

**Live verification evidence (2026-12-27 UTC, 616 dates available through `A2026321` / `2026-11-17`):**
- `gorakhpur` (`26.7606, 83.3732`, tile `h25v06`): HTTP `200`, raw NDVI `2155` → **`0.2155`**, `pixel_reliability=1` (`marginal`), `VI_Quality=37013` (`modland_qa=1`, `marginal_check_qa`).
- `mahoba` (`25.2953, 79.863`, tile `h25v06`): HTTP `200`, raw NDVI `4789` → **`0.4789`**, `pixel_reliability=1` (`marginal`), `VI_Quality=2261` (`modland_qa=1`, `marginal_check_qa`).
- **Limitations:** Single ~231.7 m representative-point pixel only (NOT a district-wide vegetation average, crop-loss survey, or drought declaration). `MOD13Q1` does NOT provide Sentinel-1 SAR flood-extent masks or NDWI.

### Optional User-Supplied SRTM/DEM GeoTIFF (`ElevationDataProvider`)

Place an `EPSG:4326` single-band elevation raster at `backend/data/geoshield/<district>/dem.tif` to enable real local terrain summaries at `GET /api/v1/geoshield/elevation/{location}`. Uses `rasterio` if installed; otherwise uses a built-in stdlib + `numpy` reader supporting uncompressed single-band GeoTIFFs (rejecting compressed/non-`EPSG:4326`/all-nodata rasters honestly). Computes min/mean/max/point elevation, nodata fraction, SHA-256, and metric `numpy.gradient` slope (degrees). `flow_accumulation` and `twi` remain `null` until D8 hydrological routing is implemented. When `dem.tif` is absent, returns `status="benchmark_only"` using static district metadata elevation.

### Historical Assessment Replay (Zero Future Leakage)

`GET /api/v1/geoshield/replay/{location}?hazard=flood|drought&dates=YYYY-MM-DD,...` replays existing cached `FloodIntelligenceService` / `DroughtIntelligenceService` assessments while checking `latest_observation_used <= as_of_date`. Strictly separated from independent ground-truth validation: `independent_validation_available=false`, `observed_events_supplied=false`, and `skill_metrics=null` until labeled real-world flood/drought event records are supplied.

### Incoming Official NDMA SACHET CAP v1.2 Public Alerts

Free, public, unauthenticated incoming alert reader (`backend/app/services/official_alerts.py`, exposed at `GET /api/v1/geoshield/official-alerts?location=...&scope=district_or_state|all_india`):
- **Index URL:** `https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml` (HTTP `200`, live portal serves XSLT-rendered `text/html;charset=UTF-8` listing `FetchXMLFile?identifier=...` links; parser supports both standard RSS XML and this HTML index).
- **Detail URL:** `https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=<ID>` (returns CAP v1.2 XML with **ETag / `If-None-Match` caching**). Note: `rss_uttar_pradesh.xml` and `rss_up.xml` returned HTTP `404`; Uttar Pradesh / pilot alerts are filtered from the unified All-India feed.
- **Caching & Safety:** 15-minute index cache, per-identifier ETag cache, max 12 detail fetches per refresh, defensive `<!DOCTYPE` / `<!ENTITY` rejection, stale feed detection (`> 12 h` since newest item), explicit expiry tracking (`is_expired`), and `feed_status="unavailable"` with exact error details when unreachable.

**Live verification evidence (2026-12-27 UTC):**
- `rss_india.xml` returned HTTP `200` with **100** `FetchXMLFile` links, including **2 active Uttar Pradesh / Gorakhpur alerts**.
- `FetchXMLFile?identifier=1798360742231013` returned HTTP `200`, `etag: "xPRKuJIfIRPbhfnbDrJNRmn49rnfzoCAkGzobZaG2+k="`, `sender: Uttar-Pradesh-SDMA`, `event: Dense Fog`, `severity: Severe`, `language: en-IN`, `effective: 2026-12-27T13:52:00+05:30`, `expires: 2026-12-28T13:52:00+05:30`, `areaDesc: 14 districts of Uttar Pradesh`, `instruction: Please follow SDMA guidelines.`
- Strictly **incoming public alerts only** — distinct from JalRakshak model estimates and local simulated outbox drafts. Outbound publication requires authorized DM/UPSDMA/SACHET gateway credentials (labeled Coming Soon).

### Informational OpenStreetMap (ODbL 1.0) Roads & Mapped Facilities

Reproducible script: `backend/venv/bin/python scripts/prepare_osm_layers.py`  
License & Attribution: **ODbL-1.0**, `© OpenStreetMap contributors` (https://www.openstreetmap.org/copyright), queried via Overpass API (`https://overpass-api.de/api/interpreter`) and clipped strictly to `backend/data/boundaries/district-<slug>.geojson`.

| District | File | Features | Size (bytes) | Retrieved (UTC) | Raw Response SHA-256 (prefix) | Class Breakdown |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `gorakhpur` | `osm_roads_major.geojson` | 1,889 | 1,687,132 | `2026-12-27T12:56:16Z` | `c975fa30ff9e` | `motorway:167, motorway_link:10, primary:134, primary_link:14, secondary:164, secondary_link:1, tertiary:956, tertiary_link:10, trunk:335, trunk_link:98` |
| `gorakhpur` | `osm_facilities.geojson` | 167 | 60,597 | `2026-12-27T12:56:25Z` | `e68f523253c2` | `clinic:23, college:3, community_centre:5, hospital:123, school:13` (`0` shelters) |
| `mahoba` | `osm_roads_major.geojson` | 418 | 466,863 | `2026-12-27T12:56:29Z` | `d44755e0266e` | `motorway:28, motorway_link:18, primary:9, secondary:21, tertiary:285, trunk:57` |
| `mahoba` | `osm_facilities.geojson` | 5 | 2,938 | `2026-12-27T12:56:35Z` | `41b4904ff6fd` | `college:1, hospital:4` (`0` schools, `0` clinics, `0` shelters) |

**Strict non-operational guardrails:**
- Exposed through `GET /api/v1/geoshield/gis/layers` with `layer_role: "informational_osm"`, `is_informational_only: true`, `license: "ODbL-1.0"`, attribution, retrieval date, and coverage limitations.
- Every OSM road feature sets `community_mapped: true`, `verified: false`, `passability_verified: false`, `closures_integrated: false`. Minor/unclassified/residential/unpaved rural roads are excluded.
- Every OSM facility feature sets `community_mapped: true`, `verified: false`, `official_shelter: false`.
- **Coverage limitation evidence:** Mahoba has only 5 community-mapped facilities (0 schools/clinics/shelters) and Gorakhpur has only 13 schools and 0 shelters mapped in OSM. These files are kept strictly separate from `exposure_assets.geojson`, `shelters.json`, and `road_graph.json`, so Phase 6 (`HumanImpactService`) stays `data_unavailable` and Phase 7 (`EvacuationPlanningService`) stays `unavailable` with `road_network_graph` still listed as missing.

## Remaining limitations

Population exposure requires an **independently validated** (`independently_validated: true`) and **time-appropriate** (UTC `valid_from` / `valid_to` covering `as_of`) hazard footprint. A population total alone cannot establish affected population, so Phase 6 remains `blocked_by_data` / `data_unavailable` with `affected_population: null` even though WorldPop R2024B pilot extracts are connected on disk. Facility, household, road, and cropland layers remain absent. Official CWC flood stage gauges, upstream Nepal discharge releases, embankment status, validated inundation depth rasters/polygons, in-situ soil moisture, crop surveys, groundwater piezometers, and reservoir feeds remain unintegrated. Official shelter registries, road network graphs, and live road/bridge closures are unavailable. GeoShield therefore retains `foundation_only` status for Phases 3–5 and `blocked_by_data` status for Phases 6–7. No route is approved for operational use.

The local extracts are for the two pilot districts only. Other districts show unavailable. Operational deployment requires local authority review, appropriate data access and independent validation.
