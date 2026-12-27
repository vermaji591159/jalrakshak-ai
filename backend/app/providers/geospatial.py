"""
JalRakshak GeoShield — Map, Elevation, Satellite & Object Storage Provider Abstractions

Defines provider-independent domain protocols backed by existing local services and
verified free public scientific endpoints:
- MapLayerProvider        -> wraps GISCatalogService (no duplication)
- ElevationDataProvider   -> user-supplied SRTM/DEM GeoTIFF (rasterio if installed,
                             else stdlib+numpy uncompressed GeoTIFF reader) with
                             honest static benchmark fallback when no raster exists
- SatelliteDataProvider   -> ORNL DAAC MODIS MOD13Q1 16-day 250 m NDVI subset API
                             (free, unauthenticated, quality-gated, 1-hour TTL cache)
                             plus UnavailableSatelliteDataProvider stub retained for compat
- ObjectStorageProvider   -> wraps existing LocalStorageBackend from services.storage_service
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import struct
import time
from typing import Any, Dict, List, Literal, Optional, Protocol, Tuple, runtime_checkable

import httpx
import numpy as np
from pydantic import BaseModel, Field

from ..core.settings import get_settings
from ..pipeline.ingestion import DataIngestionService
from ..schemas.geoshield import GISCatalogReport
from ..services.gis_service import GISCatalogService
from ..services.storage_service import LocalStorageBackend, StorageTier

MODIS_BASE_URL = "https://modis.ornl.gov/rst/api/v1"
MODIS_PRODUCT = "MOD13Q1"
MODIS_NDVI_BAND = "250m_16_days_NDVI"
MODIS_RELIABILITY_BAND = "250m_16_days_pixel_reliability"
MODIS_VI_QA_BAND = "250m_16_days_VI_Quality"
MODIS_NDVI_SCALE = 0.0001
MODIS_NDVI_FILL = -3000
MODIS_NDVI_MIN_RAW = -2000
MODIS_NDVI_MAX_RAW = 10000
MODIS_CACHE_TTL_SECONDS = 3600.0
MODIS_CACHE: Dict[str, Tuple[float, "SatelliteImageryStatus"]] = {}

_PIXEL_RELIABILITY_LABELS: Dict[int, str] = {
    -1: "fill_no_data",
    0: "good",
    1: "marginal",
    2: "snow_ice",
    3: "cloudy",
}

_MAX_DEM_BYTES = 250 * 1024 * 1024  # 250 MB safety bound


# ---------------------------------------------------------------------------
# 1. Map Layer Provider (wraps existing GISCatalogService)
# ---------------------------------------------------------------------------
@runtime_checkable
class MapLayerProvider(Protocol):
    provider_name: str

    def get_catalog(self) -> GISCatalogReport:
        ...


class LocalGeoJSONMapLayerProvider:
    """Wraps existing GISCatalogService to avoid duplicating GeoJSON inventory logic."""

    provider_name: str = "local_geojson_catalog"

    def __init__(self, service: Optional[GISCatalogService] = None):
        self._service = service or GISCatalogService()

    def get_catalog(self) -> GISCatalogReport:
        return self._service.build_catalog()


# ---------------------------------------------------------------------------
# 2. Elevation Data Provider (user-supplied GeoTIFF DEM + static benchmark fallback)
# ---------------------------------------------------------------------------
class ElevationSummary(BaseModel):
    location_id: str
    status: Literal["local_dem_available", "benchmark_only", "invalid_raster", "unavailable"] = "benchmark_only"
    benchmark_elevation_m: Optional[float] = None
    is_raster_dem_available: bool = False
    dem_filename: Optional[str] = None
    dem_crs: Optional[str] = None
    dem_reader_backend: Optional[str] = None
    dem_width: Optional[int] = None
    dem_height: Optional[int] = None
    dem_resolution_m: Optional[float] = None
    dem_nodata_fraction: Optional[float] = None
    dem_min_elevation_m: Optional[float] = None
    dem_mean_elevation_m: Optional[float] = None
    dem_max_elevation_m: Optional[float] = None
    dem_point_elevation_m: Optional[float] = None
    dem_source_sha256: Optional[str] = None
    slope_deg: Optional[float] = None
    max_slope_deg: Optional[float] = None
    flow_accumulation: Optional[float] = None
    twi: Optional[float] = None
    validation_errors: List[str] = Field(default_factory=list)
    provider_name: str
    source: str
    missing_inputs: List[str] = Field(default_factory=list)
    limitation: str


@runtime_checkable
class ElevationDataProvider(Protocol):
    provider_name: str

    def get_elevation(self, location: str) -> ElevationSummary:
        ...


def _read_uncompressed_geotiff(path: Path) -> Tuple[np.ndarray, float, float, float, float, Optional[float], str]:
    """
    Minimal pure-stdlib + numpy reader for single-band uncompressed EPSG:4326 GeoTIFFs.
    Returns (array_float64, pixel_scale_x_deg, pixel_scale_y_deg, tie_lng, tie_lat, nodata, crs_label).
    """
    raw = path.read_bytes()
    if len(raw) < 8:
        raise ValueError("File too small to be a valid TIFF.")
    order_bytes = raw[:2]
    if order_bytes == b"II":
        endian = "<"
    elif order_bytes == b"MM":
        endian = ">"
    else:
        raise ValueError("Invalid TIFF byte-order marker.")

    magic, ifd_offset = struct.unpack_from(f"{endian}HI", raw, 2)
    if magic != 42:
        raise ValueError(f"Unsupported TIFF magic number {magic} (BigTIFF not supported without rasterio).")
    if ifd_offset + 2 > len(raw):
        raise ValueError("Truncated TIFF IFD offset.")

    num_entries = struct.unpack_from(f"{endian}H", raw, ifd_offset)[0]
    type_sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
    type_fmts = {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d"}

    tags: Dict[int, Any] = {}
    for i in range(num_entries):
        entry_off = ifd_offset + 2 + i * 12
        if entry_off + 12 > len(raw):
            raise ValueError("Truncated TIFF IFD entry.")
        tag, ttype, count, val_raw = struct.unpack_from(f"{endian}HHII", raw, entry_off)
        tsize = type_sizes.get(ttype)
        if tsize is None:
            continue
        total_bytes = tsize * count
        if total_bytes <= 4:
            val_bytes = raw[entry_off + 8 : entry_off + 8 + total_bytes]
        else:
            if val_raw + total_bytes > len(raw):
                raise ValueError(f"Truncated TIFF tag {tag} payload.")
            val_bytes = raw[val_raw : val_raw + total_bytes]

        if ttype == 2:
            tags[tag] = val_bytes.rstrip(b"\x00").decode("ascii", errors="ignore")
        elif ttype in type_fmts:
            vals = struct.unpack(f"{endian}{count}{type_fmts[ttype]}", val_bytes)
            tags[tag] = vals[0] if count == 1 else list(vals)

    width = int(tags.get(256, 0))
    height = int(tags.get(257, 0))
    if width <= 0 or height <= 0:
        raise ValueError("GeoTIFF missing valid ImageWidth/ImageLength.")
    compression = int(tags.get(259, 1))
    if compression != 1:
        raise ValueError(
            f"GeoTIFF uses compression={compression}; install rasterio to read compressed DEM rasters."
        )
    samples_per_pixel = int(tags.get(277, 1))
    if samples_per_pixel != 1:
        raise ValueError(f"Expected single-band DEM raster, found {samples_per_pixel} bands.")
    bits_per_sample = int(tags.get(258, 16))
    sample_format = int(tags.get(339, 1))  # 1=uint, 2=int, 3=float

    dtype_map = {
        (1, 8): np.uint8,
        (1, 16): np.uint16,
        (1, 32): np.uint32,
        (2, 8): np.int8,
        (2, 16): np.int16,
        (2, 32): np.int32,
        (3, 32): np.float32,
        (3, 64): np.float64,
    }
    base_dtype = dtype_map.get((sample_format, bits_per_sample))
    if base_dtype is None:
        raise ValueError(f"Unsupported sample_format={sample_format}, bits_per_sample={bits_per_sample}.")
    np_dtype = np.dtype(base_dtype).newbyteorder(endian)

    strip_offsets = tags.get(273)
    strip_counts = tags.get(279)
    if strip_offsets is None or strip_counts is None:
        raise ValueError("Tiled or strip-less GeoTIFF requires rasterio.")
    offsets = [strip_offsets] if isinstance(strip_offsets, int) else list(strip_offsets)
    counts = [strip_counts] if isinstance(strip_counts, int) else list(strip_counts)
    if len(offsets) != len(counts):
        raise ValueError("Mismatched StripOffsets and StripByteCounts lengths.")

    chunks = bytearray()
    for off, cnt in zip(offsets, counts):
        if off + cnt > len(raw):
            raise ValueError("Truncated TIFF image strip.")
        chunks.extend(raw[off : off + cnt])
    expected_bytes = width * height * np_dtype.itemsize
    if len(chunks) < expected_bytes:
        raise ValueError("TIFF pixel payload shorter than width * height * bytes_per_sample.")
    arr = np.frombuffer(bytes(chunks[:expected_bytes]), dtype=np_dtype).reshape((height, width)).astype(np.float64)

    pixel_scale = tags.get(33550)
    tiepoint = tags.get(33922)
    if not isinstance(pixel_scale, list) or len(pixel_scale) < 2:
        raise ValueError("GeoTIFF missing ModelPixelScaleTag (33550).")
    scale_x = abs(float(pixel_scale[0]))
    scale_y = abs(float(pixel_scale[1]))
    if not (math.isfinite(scale_x) and math.isfinite(scale_y) and scale_x > 0 and scale_y > 0):
        raise ValueError("GeoTIFF has invalid pixel scale.")
    tie_lng = float(tiepoint[3]) if isinstance(tiepoint, list) and len(tiepoint) >= 6 else 0.0
    tie_lat = float(tiepoint[4]) if isinstance(tiepoint, list) and len(tiepoint) >= 6 else 0.0

    # Parse GeoKeyDirectoryTag (34735) when present to reject non-EPSG:4326 projections.
    crs_label = "EPSG:4326"
    geokeys = tags.get(34735)
    if isinstance(geokeys, list) and len(geokeys) >= 4:
        nkeys = int(geokeys[3])
        for k in range(nkeys):
            base_i = 4 + k * 4
            if base_i + 3 >= len(geokeys):
                break
            key_id, tiff_tag_loc, _, val_offset = geokeys[base_i : base_i + 4]
            if key_id == 2048 and tiff_tag_loc == 0:  # GeographicTypeGeoKey
                if val_offset != 4326:
                    raise ValueError(f"Unsupported GeoTIFF CRS EPSG:{val_offset} (only EPSG:4326 supported).")
                crs_label = "EPSG:4326"
            elif key_id == 3072 and tiff_tag_loc == 0:  # ProjectedCSTypeGeoKey
                raise ValueError(f"Unsupported projected GeoTIFF CRS EPSG:{val_offset} (only EPSG:4326 supported).")

    nodata: Optional[float] = None
    raw_nodata = tags.get(42113)
    if isinstance(raw_nodata, str) and raw_nodata.strip():
        try:
            nd = float(raw_nodata.strip())
            if math.isfinite(nd):
                nodata = nd
        except ValueError:
            pass

    return arr, scale_x, scale_y, tie_lng, tie_lat, nodata, crs_label


def _compute_dem_metrics(
    dem_path: Path,
    req_lat: float,
    req_lng: float,
) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    try:
        size_bytes = dem_path.stat().st_size
    except OSError as exc:
        return None, [f"{dem_path.name}: cannot stat file ({exc})."]
    if size_bytes > _MAX_DEM_BYTES:
        return None, [f"{dem_path.name}: exceeds {_MAX_DEM_BYTES // (1024 * 1024)} MB safety limit."]

    sha256 = hashlib.sha256(dem_path.read_bytes()).hexdigest()
    backend_name = "stdlib_numpy_uncompressed_geotiff"

    try:
        import rasterio  # type: ignore

        backend_name = "rasterio"
        with rasterio.open(dem_path) as src:
            epsg = src.crs.to_epsg() if src.crs else None
            if epsg != 4326:
                return None, [f"{dem_path.name}: incompatible CRS {src.crs} (only EPSG:4326 supported)."]
            arr = src.read(1).astype(np.float64)
            scale_x = abs(float(src.transform.a))
            scale_y = abs(float(src.transform.e))
            tie_lng = float(src.transform.c)
            tie_lat = float(src.transform.f)
            nodata = float(src.nodata) if src.nodata is not None and math.isfinite(float(src.nodata)) else None
            crs_label = "EPSG:4326"
    except ImportError:
        try:
            arr, scale_x, scale_y, tie_lng, tie_lat, nodata, crs_label = _read_uncompressed_geotiff(dem_path)
        except Exception as exc:
            return None, [f"{dem_path.name}: {exc}"]
    except Exception as exc:
        return None, [f"{dem_path.name}: rasterio failed to read ({exc})."]

    height, width = arr.shape
    mask = ~np.isfinite(arr)
    if nodata is not None:
        mask = mask | (arr == nodata)
    valid_vals = arr[~mask]
    if valid_vals.size == 0:
        return None, [f"{dem_path.name}: raster contains no valid elevation pixels (all nodata/non-finite)."]

    nodata_fraction = float(mask.sum()) / float(arr.size)
    center_lat = tie_lat - (height * 0.5) * scale_y
    dy_m = max(0.1, scale_y * 111132.92)
    dx_m = max(0.1, scale_x * 111412.84 * max(0.01, math.cos(math.radians(center_lat))))
    res_m = round(0.5 * (dx_m + dy_m), 2)

    mean_slope: Optional[float] = None
    max_slope: Optional[float] = None
    if height >= 2 and width >= 2:
        clean_arr = arr.copy()
        clean_arr[mask] = np.nan
        grad_y, grad_x = np.gradient(clean_arr, dy_m, dx_m)
        slope_arr = np.degrees(np.arctan(np.hypot(grad_x, grad_y)))
        valid_slopes = slope_arr[np.isfinite(slope_arr)]
        if valid_slopes.size > 0:
            mean_slope = round(float(np.mean(valid_slopes)), 2)
            max_slope = round(float(np.max(valid_slopes)), 2)

    point_elev: Optional[float] = None
    col = int((req_lng - tie_lng) / scale_x) if scale_x > 0 else -1
    row = int((tie_lat - req_lat) / scale_y) if scale_y > 0 else -1
    if 0 <= row < height and 0 <= col < width and not mask[row, col]:
        point_elev = round(float(arr[row, col]), 2)

    return {
        "dem_filename": dem_path.name,
        "dem_crs": crs_label,
        "dem_reader_backend": backend_name,
        "dem_width": int(width),
        "dem_height": int(height),
        "dem_resolution_m": res_m,
        "dem_nodata_fraction": round(nodata_fraction, 4),
        "dem_min_elevation_m": round(float(np.min(valid_vals)), 2),
        "dem_mean_elevation_m": round(float(np.mean(valid_vals)), 2),
        "dem_max_elevation_m": round(float(np.max(valid_vals)), 2),
        "dem_point_elevation_m": point_elev,
        "dem_source_sha256": sha256,
        "slope_deg": mean_slope,
        "max_slope_deg": max_slope,
    }, errors


class LocalBenchmarkElevationProvider:
    """Reads optional local SRTM/DEM GeoTIFF (dem.tif), else returns static benchmark metadata."""

    provider_name: str = "local_dem_or_benchmark"

    def __init__(self, local_inputs_dir: Optional[Path] = None):
        self._local_inputs_dir = local_inputs_dir

    def get_elevation(self, location: str) -> ElevationSummary:
        info = DataIngestionService().get_district_info(location)
        slug = info["id"]
        elev = info.get("elevation_m")
        elev_val = float(elev) if isinstance(elev, (int, float)) and not isinstance(elev, bool) else None

        base_dir = (self._local_inputs_dir or (get_settings().data_dir / "geoshield")) / slug
        dem_path = base_dir / "dem.tif"
        if dem_path.exists():
            metrics, errs = _compute_dem_metrics(dem_path, float(info["lat"]), float(info["lng"]))
            if metrics is not None:
                return ElevationSummary(
                    location_id=slug,
                    status="local_dem_available",
                    benchmark_elevation_m=elev_val,
                    is_raster_dem_available=True,
                    flow_accumulation=None,
                    twi=None,
                    validation_errors=errs,
                    provider_name=self.provider_name,
                    source=f"User-supplied local GeoTIFF ({dem_path.name})",
                    missing_inputs=["d8_flow_accumulation_router", "topographic_wetness_index"],
                    limitation=(
                        "Elevation and slope computed from user-supplied local EPSG:4326 DEM raster. "
                        "Flow accumulation and TWI remain uncalculated (no D8 hydrological routing implemented)."
                    ),
                    **metrics,
                )
            return ElevationSummary(
                location_id=slug,
                status="invalid_raster",
                benchmark_elevation_m=elev_val,
                is_raster_dem_available=False,
                dem_filename=dem_path.name,
                validation_errors=errs,
                provider_name=self.provider_name,
                source="Invalid user-supplied local GeoTIFF; benchmark retained",
                missing_inputs=["valid_epsg4326_dem_geotiff"],
                limitation=(
                    "User-supplied dem.tif could not be validated; no raster slope/elevation metrics generated."
                ),
            )

        return ElevationSummary(
            location_id=slug,
            status="benchmark_only" if elev_val is not None else "unavailable",
            benchmark_elevation_m=elev_val,
            is_raster_dem_available=False,
            slope_deg=None,
            max_slope_deg=None,
            flow_accumulation=None,
            twi=None,
            provider_name=self.provider_name,
            source="Registered district metadata benchmark (non-raster)",
            missing_inputs=["srtm_30m_dem_geotiff", "copernicus_dem_glo30"],
            limitation=(
                "Static representative benchmark elevation only. Supply backend/data/geoshield/<district>/dem.tif "
                "(EPSG:4326 GeoTIFF) to compute local elevation & slope; flow accumulation and TWI remain uncalculated."
            ),
        )


# ---------------------------------------------------------------------------
# 3. Satellite Data Provider (ORNL DAAC MODIS MOD13Q1 NDVI + unavailable fallback)
# ---------------------------------------------------------------------------
class SatelliteImageryStatus(BaseModel):
    location_id: str
    status: Literal["available", "low_quality_excluded", "unavailable"] = "unavailable"
    is_imagery_available: bool = False
    is_flood_mask_available: bool = False
    ndwi_mean: Optional[float] = None
    product: Optional[str] = None
    ndvi_value: Optional[float] = None
    ndvi_raw: Optional[int] = None
    ndvi_scale_factor: Optional[float] = None
    ndvi_valid_range: Optional[str] = None
    composite_date: Optional[str] = None
    modis_date: Optional[str] = None
    tile: Optional[str] = None
    cell_size_m: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    pixel_reliability: Optional[int] = None
    pixel_reliability_label: Optional[str] = None
    vi_quality_raw: Optional[int] = None
    modland_qa: Optional[int] = None
    quality_label: Optional[str] = None
    is_quality_reliable: Optional[bool] = None
    spatial_coverage: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[str] = None
    provider_name: str
    supported_missions: List[str] = Field(default_factory=list)
    missing_dependencies: List[str] = Field(default_factory=list)
    limitation: str


@runtime_checkable
class SatelliteDataProvider(Protocol):
    provider_name: str

    def get_imagery_status(self, location: str) -> SatelliteImageryStatus:
        ...


def parse_modis_ndvi_bundle(
    ndvi_payload: Dict[str, Any],
    reliability_payload: Optional[Dict[str, Any]],
    vi_qa_payload: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Parses and quality-gates a single-pixel ORNL DAAC MOD13Q1 subset response.
    Documented MOD13Q1 scale=0.0001, fill=-3000, valid_range=[-2000, 10000].
    """
    subset = ndvi_payload.get("subset") or []
    if not subset or not isinstance(subset[0], dict):
        return {"status": "unavailable", "reason": "No NDVI subset records returned."}
    rec = subset[0]
    raw_list = rec.get("data") or []
    if not raw_list:
        return {"status": "unavailable", "reason": "Empty NDVI pixel array."}
    raw_ndvi = raw_list[0]
    modis_date = rec.get("modis_date")
    calendar_date = rec.get("calendar_date")
    tile = rec.get("tile")
    cellsize = ndvi_payload.get("cellsize")
    cell_size_m = round(float(cellsize), 2) if isinstance(cellsize, (int, float)) and not isinstance(cellsize, bool) else None

    if isinstance(raw_ndvi, bool) or not isinstance(raw_ndvi, (int, float)) or not math.isfinite(raw_ndvi):
        return {"status": "unavailable", "reason": "Non-numeric NDVI pixel value.", "modis_date": modis_date, "composite_date": calendar_date}
    raw_int = int(round(raw_ndvi))
    if raw_int == MODIS_NDVI_FILL or raw_int < MODIS_NDVI_MIN_RAW or raw_int > MODIS_NDVI_MAX_RAW:
        return {
            "status": "unavailable",
            "reason": f"NDVI pixel is fill/out-of-range ({raw_int}).",
            "ndvi_raw": raw_int,
            "modis_date": modis_date,
            "composite_date": calendar_date,
            "tile": tile,
            "cell_size_m": cell_size_m,
        }

    # Parse documented pixel reliability (0=good, 1=marginal, 2=snow/ice, 3=cloudy, -1=fill)
    rel_val: Optional[int] = None
    rel_label: Optional[str] = None
    if isinstance(reliability_payload, dict):
        rel_sub = reliability_payload.get("subset") or []
        if rel_sub and isinstance(rel_sub[0], dict):
            r_data = rel_sub[0].get("data") or []
            if r_data and isinstance(r_data[0], (int, float)) and not isinstance(r_data[0], bool):
                rel_val = int(r_data[0])
                rel_label = _PIXEL_RELIABILITY_LABELS.get(rel_val, "unknown")

    # Parse documented VI_Quality bitfield (bits 0-1: MODLAND QA)
    vi_qa_val: Optional[int] = None
    modland_qa: Optional[int] = None
    if isinstance(vi_qa_payload, dict):
        qa_sub = vi_qa_payload.get("subset") or []
        if qa_sub and isinstance(qa_sub[0], dict):
            q_data = qa_sub[0].get("data") or []
            if q_data and isinstance(q_data[0], (int, float)) and not isinstance(q_data[0], bool):
                vi_qa_val = int(q_data[0])
                modland_qa = vi_qa_val & 0b11

    # Strict QA gating: never expose cloudy/snow/not-produced pixels as usable NDVI.
    unreliable = (rel_val in (-1, 2, 3)) or (modland_qa in (2, 3))
    if unreliable:
        return {
            "status": "low_quality_excluded",
            "ndvi_value": None,
            "ndvi_raw": raw_int,
            "composite_date": calendar_date,
            "modis_date": modis_date,
            "tile": tile,
            "cell_size_m": cell_size_m,
            "pixel_reliability": rel_val,
            "pixel_reliability_label": rel_label,
            "vi_quality_raw": vi_qa_val,
            "modland_qa": modland_qa,
            "quality_label": "excluded_cloudy_or_unreliable",
            "is_quality_reliable": False,
        }

    if rel_val == 0 and modland_qa == 0:
        quality_label = "good"
    elif rel_val == 1 or modland_qa == 1:
        quality_label = "marginal_check_qa"
    else:
        quality_label = "qa_incomplete"

    return {
        "status": "available",
        "ndvi_value": round(raw_int * MODIS_NDVI_SCALE, 4),
        "ndvi_raw": raw_int,
        "composite_date": calendar_date,
        "modis_date": modis_date,
        "tile": tile,
        "cell_size_m": cell_size_m,
        "pixel_reliability": rel_val,
        "pixel_reliability_label": rel_label,
        "vi_quality_raw": vi_qa_val,
        "modland_qa": modland_qa,
        "quality_label": quality_label,
        "is_quality_reliable": True,
    }


class MODISNDVISatelliteProvider:
    """
    Free public ORNL DAAC MODIS MOD13Q1 (16-day, ~231.7 m) representative-point NDVI provider.
    Request-triggered, 1-hour cached, strictly non-official vegetation context only.
    Does NOT produce SAR flood-extent masks or district-wide NDWI averages.
    """

    provider_name: str = "ornl_daac_modis_mod13q1"

    def get_imagery_status(self, location: str) -> SatelliteImageryStatus:
        """Sync wrapper satisfying SatelliteDataProvider protocol."""
        return UnavailableSatelliteDataProvider().get_imagery_status(location)

    async def fetch_ndvi(self, location: str) -> SatelliteImageryStatus:
        info = DataIngestionService().get_district_info(location)
        slug, lat, lng = info["id"], float(info["lat"]), float(info["lng"])
        now_dt = datetime.now(timezone.utc)
        cached = MODIS_CACHE.get(slug)
        if cached and time.monotonic() - cached[0] < MODIS_CACHE_TTL_SECONDS:
            return cached[1]

        common = dict(
            location_id=slug,
            product=MODIS_PRODUCT,
            ndvi_scale_factor=MODIS_NDVI_SCALE,
            ndvi_valid_range=f"{MODIS_NDVI_MIN_RAW}..{MODIS_NDVI_MAX_RAW} (fill={MODIS_NDVI_FILL})",
            latitude=lat,
            longitude=lng,
            spatial_coverage="Single ~231.7 m MODIS pixel at district representative coordinates (NOT district-wide average)",
            source="ORNL DAAC MODIS Global Subset Web Service (MOD13Q1 Terra 16-day)",
            source_url="https://modis.ornl.gov/rst/globalsubset_ui/",
            retrieved_at=now_dt.isoformat(),
            provider_name=self.provider_name,
            supported_missions=["MODIS Terra MOD13Q1 (NDVI)", "Sentinel-1 SAR (unintegrated)", "Sentinel-2 Optical (unintegrated)"],
            missing_dependencies=[
                "Sentinel-1 SAR / validated flood-extent masks",
                "District-wide aggregated satellite rasters & historical NDVI anomaly baselines",
            ],
        )

        try:
            async with httpx.AsyncClient(timeout=40.0) as client:
                dr = await client.get(
                    f"{MODIS_BASE_URL}/{MODIS_PRODUCT}/dates",
                    params={"latitude": lat, "longitude": lng},
                )
                dr.raise_for_status()
                dates = (dr.json().get("dates") or [])
                if not dates:
                    raise ValueError("No MODIS composite dates available.")
                last_date = str(dates[-1]["modis_date"])

                async def _get_band(band: str) -> Optional[Dict[str, Any]]:
                    resp = await client.get(
                        f"{MODIS_BASE_URL}/{MODIS_PRODUCT}/subset",
                        params={
                            "latitude": lat,
                            "longitude": lng,
                            "band": band,
                            "startDate": last_date,
                            "endDate": last_date,
                            "kmAboveBelow": 0,
                            "kmLeftRight": 0,
                        },
                    )
                    if resp.status_code != 200:
                        return None
                    return resp.json()

                ndvi_payload, rel_payload, qa_payload = await asyncio.gather(
                    _get_band(MODIS_NDVI_BAND),
                    _get_band(MODIS_RELIABILITY_BAND),
                    _get_band(MODIS_VI_QA_BAND),
                )
                if ndvi_payload is None:
                    raise ValueError("MODIS NDVI band request failed.")

            parsed = parse_modis_ndvi_bundle(ndvi_payload, rel_payload, qa_payload)
            st = parsed["status"]
            limitation = (
                "Single 250 m representative-point MODIS MOD13Q1 16-day composite NDVI only "
                "(not a district-wide vegetation average, crop-loss survey, or drought declaration). "
                "MOD13Q1 does not provide SAR flood-extent masks or NDWI. "
                + (
                    "Pixel excluded due to cloudy/snow/unreliable QA flag."
                    if st == "low_quality_excluded"
                    else (
                        "MODLAND QA indicates 'check other QA / marginal'; interpret alongside rainfall & soil data."
                        if parsed.get("quality_label") == "marginal_check_qa"
                        else "Check ORNL DAAC MODIS documentation for tile/composite latency."
                    )
                )
            )
            result = SatelliteImageryStatus(
                **common,
                status=st,
                is_imagery_available=(st == "available"),
                is_flood_mask_available=False,
                ndwi_mean=None,
                ndvi_value=parsed.get("ndvi_value"),
                ndvi_raw=parsed.get("ndvi_raw"),
                composite_date=parsed.get("composite_date"),
                modis_date=parsed.get("modis_date"),
                tile=parsed.get("tile"),
                cell_size_m=parsed.get("cell_size_m"),
                pixel_reliability=parsed.get("pixel_reliability"),
                pixel_reliability_label=parsed.get("pixel_reliability_label"),
                vi_quality_raw=parsed.get("vi_quality_raw"),
                modland_qa=parsed.get("modland_qa"),
                quality_label=parsed.get("quality_label"),
                is_quality_reliable=parsed.get("is_quality_reliable"),
                limitation=limitation,
            )
            if st in ("available", "low_quality_excluded"):
                MODIS_CACHE[slug] = (time.monotonic(), result)
            return result
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            return SatelliteImageryStatus(
                **common,
                status="unavailable",
                is_imagery_available=False,
                is_flood_mask_available=False,
                ndwi_mean=None,
                limitation=(
                    f"ORNL DAAC MODIS MOD13Q1 endpoint unavailable ({type(exc).__name__}: {exc}). "
                    "No NDVI values are simulated."
                ),
            )


class UnavailableSatelliteDataProvider:
    """Honest local stub when no authenticated EO/SAR satellite feed is used."""

    provider_name: str = "satellite_unavailable_local"

    def get_imagery_status(self, location: str) -> SatelliteImageryStatus:
        info = DataIngestionService().get_district_info(location)
        return SatelliteImageryStatus(
            location_id=info["id"],
            status="unavailable",
            is_imagery_available=False,
            is_flood_mask_available=False,
            ndwi_mean=None,
            provider_name=self.provider_name,
            supported_missions=["MODIS Terra MOD13Q1 (NDVI)", "Sentinel-1 SAR", "Sentinel-2 Optical"],
            missing_dependencies=[
                "Live ORNL DAAC MODIS request not invoked in sync stub",
                "Authenticated Copernicus Data Space / SAR flood-mask raster pipeline",
            ],
            limitation=(
                "No satellite imagery, SAR flood-extent masks, or NDWI rasters are bundled locally. "
                "No satellite observations are simulated."
            ),
        )


# ---------------------------------------------------------------------------
# 4. Object Storage Provider (wraps existing LocalStorageBackend)
# ---------------------------------------------------------------------------
@runtime_checkable
class ObjectStorageProvider(Protocol):
    provider_name: str
    durability: str

    def put(self, tier: StorageTier, key: str, data: bytes) -> str:
        ...

    def get(self, tier: StorageTier, key: str) -> bytes:
        ...

    def delete(self, tier: StorageTier, key: str) -> bool:
        ...

    def list_keys(self, tier: StorageTier) -> List[str]:
        ...

    def get_status(self) -> Dict[str, Any]:
        ...


class ScientificStorageAdapter:
    """Thin protocol adapter wrapping existing services.storage_service.LocalStorageBackend."""

    provider_name: str = "local_filesystem_storage"
    durability: str = "EPHEMERAL_LOCAL"

    def __init__(self, root_dir: Optional[Path] = None):
        target = root_dir or get_settings().uploads_dir
        self._backend = LocalStorageBackend(target)

    def put(self, tier: StorageTier, key: str, data: bytes) -> str:
        return str(self._backend.store(tier, key, data))

    def get(self, tier: StorageTier, key: str) -> bytes:
        return self._backend.retrieve(tier, key)

    def delete(self, tier: StorageTier, key: str) -> bool:
        return self._backend.delete(tier, key)

    def list_keys(self, tier: StorageTier) -> List[str]:
        return [p.name for p in self._backend.list_files(tier)]

    def get_status(self) -> Dict[str, Any]:
        stats = self._backend.get_storage_stats()
        stats["provider_name"] = self.provider_name
        stats["external_object_store_configured"] = False
        return stats
