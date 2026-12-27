"""
JalRakshak GeoShield — MODIS NDVI, Local DEM GeoTIFF & Historical Replay Tests

Zero live network calls, zero paid services, all synthetic GeoTIFF fixtures written to tmp_path.
"""

import asyncio
from pathlib import Path
import struct
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import httpx
import numpy as np
import pytest

from app.main import app
from app.providers import geospatial as geo
from app.providers.geospatial import (
    LocalBenchmarkElevationProvider,
    MODISNDVISatelliteProvider,
    parse_modis_ndvi_bundle,
)
from app.services.replay_service import HistoricalReplayService


def _write_minimal_geotiff(
    path: Path,
    arr: np.ndarray,
    *,
    scale_x: float = 0.001,
    scale_y: float = 0.001,
    tie_lng: float = 83.37,
    tie_lat: float = 26.77,
    nodata: float = -9999.0,
    compression: int = 1,
    epsg: int = 4326,
) -> None:
    """Writes a minimal uncompressed little-endian float32 single-band GeoTIFF for unit tests."""
    height, width = arr.shape
    pixel_bytes = arr.astype("<f4").tobytes()

    # Build IFD entries sorted by tag ID (TIFF spec requirement)
    nodata_bytes = f"{nodata}\x00".encode("ascii")
    pixel_scale = struct.pack("<ddd", scale_x, scale_y, 0.0)
    tiepoint = struct.pack("<dddddd", 0.0, 0.0, 0.0, tie_lng, tie_lat, 0.0)
    # GeoKeyDirectoryTag: version=1, rev=1.0, numKeys=2: GTModelTypeGeoKey(1024)=2(Geo), GeographicTypeGeoKey(2048)=epsg
    geokeys = struct.pack("<12H", 1, 1, 0, 2, 1024, 0, 1, 2, 2048, 0, 1, epsg)

    entries = [
        (256, 4, 1, struct.pack("<I", width)),            # ImageWidth
        (257, 4, 1, struct.pack("<I", height)),           # ImageLength
        (258, 3, 1, struct.pack("<HH", 32, 0)),           # BitsPerSample
        (259, 3, 1, struct.pack("<HH", compression, 0)),  # Compression
        (273, 4, 1, None),                                # StripOffsets (filled below)
        (277, 3, 1, struct.pack("<HH", 1, 0)),            # SamplesPerPixel
        (278, 4, 1, struct.pack("<I", height)),           # RowsPerStrip
        (279, 4, 1, struct.pack("<I", len(pixel_bytes))), # StripByteCounts
        (339, 3, 1, struct.pack("<HH", 3, 0)),            # SampleFormat = IEEE float
        (33550, 12, 3, pixel_scale),                      # ModelPixelScaleTag
        (33922, 12, 6, tiepoint),                         # ModelTiepointTag
        (34735, 3, 12, geokeys),                          # GeoKeyDirectoryTag
        (42113, 2, len(nodata_bytes), nodata_bytes),      # GDAL_NODATA
    ]

    ifd_offset = 8
    ifd_size = 2 + 12 * len(entries) + 4
    cursor = ifd_offset + ifd_size
    extra_blobs = bytearray()
    ifd_body = bytearray()

    # Compute exact start offset of pixel_bytes AFTER all out-of-line tag blobs
    type_sizes = {2: 1, 3: 2, 4: 4, 12: 8}
    pixel_offset = ifd_offset + ifd_size + sum(
        len(payload)
        for tag, ttype, count, payload in entries
        if payload is not None and count * type_sizes[ttype] > 4
    )

    # Now encode IFD cleanly
    data_cursor = ifd_offset + ifd_size
    for tag, ttype, count, payload in entries:
        if tag == 273:
            ifd_body.extend(struct.pack("<HHII", tag, ttype, count, pixel_offset))
            continue
        total = count * type_sizes[ttype]
        if total <= 4:
            ifd_body.extend(struct.pack("<HH", tag, ttype))
            ifd_body.extend(struct.pack("<I", count))
            ifd_body.extend(payload.ljust(4, b"\x00")[:4])
        else:
            ifd_body.extend(struct.pack("<HHII", tag, ttype, count, data_cursor))
            extra_blobs.extend(payload)
            data_cursor += len(payload)

    header = b"II" + struct.pack("<HI", 42, ifd_offset)
    ifd = struct.pack("<H", len(entries)) + bytes(ifd_body) + struct.pack("<I", 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + ifd + bytes(extra_blobs) + pixel_bytes)


def test_modis_ndvi_parser_scale_quality_and_exclusions():
    def _wrap(val, band="250m_16_days_NDVI"):
        return {
            "cellsize": 231.656358264,
            "subset": [{"modis_date": "A2026321", "calendar_date": "2026-11-17", "tile": "h25v06", "band": band, "data": [val]}],
        }

    # Good quality pixel
    good = parse_modis_ndvi_bundle(_wrap(6123), _wrap(0, "250m_16_days_pixel_reliability"), _wrap(0, "250m_16_days_VI_Quality"))
    assert good["status"] == "available"
    assert good["ndvi_value"] == 0.6123
    assert good["quality_label"] == "good"
    assert good["is_quality_reliable"] is True

    # Real pilot marginal/check-QA payloads captured 2026-12-27
    gkp = parse_modis_ndvi_bundle(_wrap(2155), _wrap(1, "250m_16_days_pixel_reliability"), _wrap(37013, "250m_16_days_VI_Quality"))
    assert gkp["status"] == "available"
    assert gkp["ndvi_value"] == 0.2155
    assert gkp["modland_qa"] == 1
    assert gkp["quality_label"] == "marginal_check_qa"

    mhb = parse_modis_ndvi_bundle(_wrap(4789), _wrap(1, "250m_16_days_pixel_reliability"), _wrap(2261, "250m_16_days_VI_Quality"))
    assert mhb["status"] == "available"
    assert mhb["ndvi_value"] == 0.4789
    assert mhb["modland_qa"] == 1

    # Cloudy pixel excluded
    cloudy = parse_modis_ndvi_bundle(_wrap(5000), _wrap(3, "250m_16_days_pixel_reliability"), _wrap(2, "250m_16_days_VI_Quality"))
    assert cloudy["status"] == "low_quality_excluded"
    assert cloudy["ndvi_value"] is None
    assert cloudy["is_quality_reliable"] is False

    # Fill / out-of-range / bool excluded as unavailable
    assert parse_modis_ndvi_bundle(_wrap(-3000), None, None)["status"] == "unavailable"
    assert parse_modis_ndvi_bundle(_wrap(15000), None, None)["status"] == "unavailable"
    assert parse_modis_ndvi_bundle(_wrap(True), None, None)["status"] == "unavailable"


def test_modis_provider_offline_and_mocked_endpoint():
    geo.MODIS_CACHE.clear()
    with patch("app.providers.geospatial.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = AsyncMock(side_effect=httpx.ConnectError("offline"))
        res = asyncio.run(MODISNDVISatelliteProvider().fetch_ndvi("gorakhpur"))
    assert res.status == "unavailable"
    assert res.is_imagery_available is False
    assert res.is_flood_mask_available is False
    assert res.ndvi_value is None

    # Mocked success through FastAPI endpoint
    geo.MODIS_CACHE.clear()

    async def _fake_get(url, params=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        if url.endswith("/dates"):
            resp.json.return_value = {"dates": [{"modis_date": "A2026321", "calendar_date": "2026-11-17"}]}
        else:
            band = (params or {}).get("band")
            val = {"250m_16_days_NDVI": 4789, "250m_16_days_pixel_reliability": 1, "250m_16_days_VI_Quality": 2261}[band]
            resp.json.return_value = {
                "cellsize": 231.656358264,
                "subset": [{"modis_date": "A2026321", "calendar_date": "2026-11-17", "tile": "h25v06", "band": band, "data": [val]}],
            }
        return resp

    with patch("app.providers.geospatial.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = _fake_get
        resp = TestClient(app).get("/api/v1/geoshield/satellite/mahoba")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "available"
    assert body["ndvi_value"] == 0.4789
    assert body["composite_date"] == "2026-11-17"
    assert body["is_flood_mask_available"] is False
    assert body["quality_label"] == "marginal_check_qa"
    geo.MODIS_CACHE.clear()


def test_local_dem_geotiff_reader_and_validation_guards(tmp_path: Path):
    # 1. Missing dem.tif -> benchmark_only
    absent = LocalBenchmarkElevationProvider(local_inputs_dir=tmp_path).get_elevation("gorakhpur")
    assert absent.status == "benchmark_only"
    assert absent.is_raster_dem_available is False
    assert absent.slope_deg is None

    # 2. Valid tilted EPSG:4326 GeoTIFF with one nodata cell -> local_dem_available + real slope
    dem_path = tmp_path / "gorakhpur" / "dem.tif"
    arr = np.array(
        [
            [80.0, 82.0, 84.0],
            [81.0, 83.0, 85.0],
            [82.0, -9999.0, 86.0],
        ],
        dtype=np.float32,
    )
    _write_minimal_geotiff(dem_path, arr, scale_x=0.001, scale_y=0.001, tie_lng=83.372, tie_lat=26.762)
    res = LocalBenchmarkElevationProvider(local_inputs_dir=tmp_path).get_elevation("gorakhpur")
    assert res.status == "local_dem_available"
    assert res.is_raster_dem_available is True
    assert res.dem_min_elevation_m == 80.0
    assert res.dem_max_elevation_m == 86.0
    assert res.dem_point_elevation_m == 83.0
    assert res.dem_nodata_fraction == pytest.approx(1.0 / 9.0, abs=0.01)
    assert res.slope_deg is not None and res.slope_deg > 0
    assert res.flow_accumulation is None
    assert res.twi is None
    assert res.dem_source_sha256 and len(res.dem_source_sha256) == 64

    # 3. Compressed GeoTIFF rejected cleanly without rasterio
    _write_minimal_geotiff(dem_path, arr, compression=5)
    comp = LocalBenchmarkElevationProvider(local_inputs_dir=tmp_path).get_elevation("gorakhpur")
    assert comp.status == "invalid_raster"
    assert any("rasterio" in e.lower() for e in comp.validation_errors)

    # 4. Non-EPSG:4326 CRS rejected cleanly
    _write_minimal_geotiff(dem_path, arr, epsg=4269)
    bad_crs = LocalBenchmarkElevationProvider(local_inputs_dir=tmp_path).get_elevation("gorakhpur")
    assert bad_crs.status == "invalid_raster"
    assert any("4269" in e for e in bad_crs.validation_errors)


def test_historical_replay_zero_leakage_and_no_fabricated_validation():
    svc = HistoricalReplayService()

    flood_rep = svc.replay("gorakhpur", hazard="flood", as_of_dates=["2024-07-15", "2024-08-15", "2025-08-15"])
    assert flood_rep.replay_mode == "historical_replay"
    assert flood_rep.future_data_leakage_checked is True
    assert flood_rep.any_future_leakage_detected is False
    assert flood_rep.independent_validation_available is False
    assert flood_rep.observed_events_supplied is False
    assert flood_rep.skill_metrics is None
    assert len(flood_rep.replays) == 3
    for step in flood_rep.replays:
        assert step.future_leakage_detected is False
        assert step.latest_observation_used is None or step.latest_observation_used <= step.as_of_date

    drought_rep = svc.replay("mahoba", hazard="drought", as_of_dates=["2024-05-15", "2025-10-15"])
    assert drought_rep.any_future_leakage_detected is False
    assert drought_rep.independent_validation_available is False
    assert drought_rep.skill_metrics is None

    # Endpoint returns 400 on malformed replay date
    client = TestClient(app)
    assert client.get("/api/v1/geoshield/replay/gorakhpur?dates=not-a-date").status_code == 400
    ok = client.get("/api/v1/geoshield/replay/lucknow?hazard=flood")
    assert ok.status_code == 200
    assert ok.json()["data_mode"] == "DATA_PENDING"
    assert ok.json()["any_future_leakage_detected"] is False
