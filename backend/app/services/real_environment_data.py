"""Read provenance-bearing WorldPop estimates and request-triggered environmental model data.

All remote model connectors are free, public, unauthenticated, request-triggered,
15-minute cached, and strictly non-official (never ground truth or statutory warnings).
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from typing import Dict, Optional

import httpx
from pydantic import BaseModel

from ..core.settings import get_settings
from ..pipeline.ingestion import DataIngestionService
from .local_inputs import validate_crs_4326

SOIL_FIELDS = ("soil_moisture_0_to_1cm", "soil_moisture_1_to_3cm",
               "soil_moisture_3_to_9cm", "soil_moisture_9_to_27cm",
               "soil_moisture_27_to_81cm")
SOIL_URL = "https://api.open-meteo.com/v1/forecast"

DISCHARGE_FIELDS = (
    "river_discharge",
    "river_discharge_mean",
    "river_discharge_max",
    "river_discharge_min",
)
FLOOD_API_URL = "https://flood-api.open-meteo.com/v1/flood"

POP_CACHE = {}
SOIL_CACHE = {}
HYDROLOGY_CACHE = {}


class PopulationEstimate(BaseModel):
    district_id: str
    status: str
    estimated_population: Optional[int] = None
    year: Optional[int] = None
    cell_count: int = 0
    source: Optional[str] = None
    source_sha256: Optional[str] = None
    boundary_source: Optional[str] = None
    limitation: str = "Modeled population estimate, not a census count or affected population."


def district_info(location):
    return DataIngestionService().get_district_info(location)


def population_estimate(location):
    info = district_info(location)
    slug = info["id"]
    path = get_settings().data_dir / "geoshield" / slug / "worldpop_population.geojson"
    if not path.exists():
        return PopulationEstimate(district_id=slug, status="unavailable")
    stamp = (str(path), path.stat().st_mtime_ns)
    if stamp not in POP_CACHE:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return PopulationEstimate(district_id=slug, status="invalid")
        if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
            return PopulationEstimate(district_id=slug, status="invalid")
        crs_ok, _ = validate_crs_4326(payload, path.name)
        if not crs_ok:
            return PopulationEstimate(district_id=slug, status="invalid")
        features = payload.get("features") or []
        values = []
        for f in features:
            props = f.get("properties") if isinstance(f, dict) else None
            if not isinstance(props, dict) or "population" not in props:
                return PopulationEstimate(district_id=slug, status="invalid")
            values.append(props["population"])
        if not values or any(isinstance(v, bool) or not isinstance(v, (int, float))
                             or not math.isfinite(v) or v < 0 for v in values):
            return PopulationEstimate(district_id=slug, status="invalid")
        POP_CACHE[stamp] = PopulationEstimate(
            district_id=slug,
            status="modeled_estimate",
            estimated_population=round(sum(values)),
            year=payload.get("year"),
            cell_count=len(values),
            source=payload.get("source"),
            source_sha256=payload.get("source_sha256"),
            boundary_source=payload.get("boundary_source"),
        )
    return POP_CACHE[stamp]


class SoilMoisture(BaseModel):
    district_id: str
    status: str
    values_m3_m3: Dict[str, Optional[float]] = {}
    units: str = "m³/m³"
    valid_time_utc: Optional[str] = None
    retrieved_at: str
    latitude: float
    longitude: float
    grid_latitude: Optional[float] = None
    grid_longitude: Optional[float] = None
    grid_elevation_m: Optional[float] = None
    spatial_coverage: str = "representative_point"
    model_name: str = "Open-Meteo operational forecast model (NWP blend)"
    is_official_measurement: bool = False
    source: str = "Open-Meteo forecast model"
    source_url: str = "https://open-meteo.com/en/docs"
    limitation: str = (
        "Nearest Open-Meteo forecast model grid cell estimate (not exact requested centroid), "
        "not an in-situ measurement or drought declaration."
    )


def parse_soil(payload, now):
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    eligible = []
    for i, value in enumerate(times):
        try:
            dt = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
            if dt <= now:
                eligible.append((dt, i))
        except (TypeError, ValueError):
            continue
    if not eligible:
        return None, {}
    dt, index = max(eligible)
    if (now - dt).total_seconds() > 7200:
        return None, {}
    result = {}
    for field in SOIL_FIELDS:
        values = hourly.get(field) or []
        v = values[index] if index < len(values) else None
        result[field] = float(v) if (isinstance(v, (int, float)) and not isinstance(v, bool)
                                      and math.isfinite(v) and 0 <= v <= 1) else None
    return dt.isoformat(), result


def _extract_grid_meta(payload: dict) -> dict:
    """Extracts provider-returned snapped grid cell coordinates & elevation safely."""
    out: dict = {}
    for src_key, dst_key in (
        ("latitude", "grid_latitude"),
        ("longitude", "grid_longitude"),
        ("elevation", "grid_elevation_m"),
    ):
        val = payload.get(src_key)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val):
            out[dst_key] = float(val)
    return out


async def soil_moisture(location):
    info = district_info(location)
    slug, lat, lng = info["id"], float(info["lat"]), float(info["lng"])
    now = datetime.now(timezone.utc)
    cached = SOIL_CACHE.get(slug)
    if cached and time.monotonic() - cached[0] < 900:
        return cached[1]
    base = dict(district_id=slug, latitude=lat, longitude=lng, retrieved_at=now.isoformat())
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(SOIL_URL, params={"latitude": lat, "longitude": lng,
                "hourly": ",".join(SOIL_FIELDS), "forecast_days": 1, "timezone": "UTC"})
            response.raise_for_status()
            payload = response.json()
            valid_time, values = parse_soil(payload, now)
        grid_meta = _extract_grid_meta(payload) if isinstance(payload, dict) else {}
        hourly_units = (payload.get("hourly_units") or {}) if isinstance(payload, dict) else {}
        reported_unit = next((hourly_units.get(f) for f in SOIL_FIELDS if hourly_units.get(f)), None)
        if reported_unit and reported_unit != "m³/m³":
            return SoilMoisture(**base, **grid_meta, status="unavailable",
                                limitation=f"Unexpected Open-Meteo unit '{reported_unit}' (expected m³/m³).")
        result = SoilMoisture(**base, **grid_meta,
                              status="modeled_estimate" if any(v is not None for v in values.values())
                              else "unavailable", valid_time_utc=valid_time, values_m3_m3=values)
        if result.status == "modeled_estimate":
            SOIL_CACHE[slug] = (time.monotonic(), result)
        return result
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return SoilMoisture(**base, status="unavailable")


class RiverDischargeEstimate(BaseModel):
    """Phase 3 public GloFAS v4 modeled river discharge estimate (non-official)."""

    district_id: str
    status: str
    values_m3_s: Dict[str, Optional[float]] = {}
    units: str = "m³/s"
    valid_date_utc: Optional[str] = None
    retrieved_at: str
    latitude: float
    longitude: float
    grid_latitude: Optional[float] = None
    grid_longitude: Optional[float] = None
    grid_elevation_m: Optional[float] = None
    spatial_coverage: str = "Nearest GloFAS gridded cell (~0.05° / 5 km); not guaranteed to be the main river channel"
    model_name: str = "GloFAS v4 via Open-Meteo Flood API"
    is_official_gauge: bool = False
    source: str = "Open-Meteo Flood API (GloFAS v4)"
    source_url: str = "https://open-meteo.com/en/docs/flood-api"
    limitation: str = (
        "Global gridded modeled discharge at the nearest GloFAS grid cell (returned coordinates may differ "
        "by several km from the requested district centroid and may represent a small local cell rather than "
        "the main river channel); NOT a Central Water Commission (CWC) gauge stage, embankment warning, or inundation depth."
    )


def parse_river_discharge(payload, now):
    """Parses latest eligible daily GloFAS record (<= now date and <= 3 days old)."""
    daily = payload.get("daily") or {}
    times = daily.get("time") or []
    today = now.astimezone(timezone.utc).date()
    eligible = []
    for i, value in enumerate(times):
        try:
            d = datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
            if d <= today:
                eligible.append((d, i))
        except (TypeError, ValueError):
            continue
    if not eligible:
        return None, {}
    d, index = max(eligible)
    if (today - d).days > 3:
        return None, {}
    result = {}
    for field in DISCHARGE_FIELDS:
        values = daily.get(field) or []
        v = values[index] if index < len(values) else None
        result[field] = float(v) if (
            isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v >= 0.0
        ) else None
    return d.isoformat(), result


async def river_discharge(location):
    info = district_info(location)
    slug, lat, lng = info["id"], float(info["lat"]), float(info["lng"])
    now = datetime.now(timezone.utc)
    cached = HYDROLOGY_CACHE.get(slug)
    if cached and time.monotonic() - cached[0] < 900:
        return cached[1]
    base = dict(district_id=slug, latitude=lat, longitude=lng, retrieved_at=now.isoformat())
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                FLOOD_API_URL,
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "daily": ",".join(DISCHARGE_FIELDS),
                    "past_days": 1,
                    "forecast_days": 1,
                    "timezone": "UTC",
                },
            )
            response.raise_for_status()
            payload = response.json()
            valid_date, values = parse_river_discharge(payload, now)
        grid_meta = _extract_grid_meta(payload) if isinstance(payload, dict) else {}
        daily_units = (payload.get("daily_units") or {}) if isinstance(payload, dict) else {}
        reported_unit = next((daily_units.get(f) for f in DISCHARGE_FIELDS if daily_units.get(f)), None)
        if reported_unit and reported_unit != "m³/s":
            return RiverDischargeEstimate(
                **base,
                **grid_meta,
                status="unavailable",
                limitation=f"Unexpected GloFAS unit '{reported_unit}' (expected m³/s).",
            )
        result = RiverDischargeEstimate(
            **base,
            **grid_meta,
            status="modeled_estimate" if any(v is not None for v in values.values()) else "unavailable",
            valid_date_utc=valid_date,
            values_m3_s=values,
        )
        if result.status == "modeled_estimate":
            HYDROLOGY_CACHE[slug] = (time.monotonic(), result)
        return result
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return RiverDischargeEstimate(**base, status="unavailable")
