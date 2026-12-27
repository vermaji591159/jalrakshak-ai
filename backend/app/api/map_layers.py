from fastapi import APIRouter, Query
from typing import List, Dict, Any
from datetime import datetime, timezone

from ..pipeline.ingestion import DataIngestionService
from ..engine.flood_engine import FloodRiskEngine
from ..engine.drought_engine import DroughtRiskEngine
from ..schemas.map import MapLayersResponse, DistrictMapFeature

router = APIRouter(prefix="/map", tags=["Geospatial Map Layers"])
ingestion_service = DataIngestionService()

@router.get("/layers", response_model=MapLayersResponse)
def get_map_layers(
    layer: str = Query("flood", description="Hazard layer: flood, drought, rainfall, elevation"),
    mode: str = Query("demo", description="Data mode: 'demo' or 'verified'")
) -> MapLayersResponse:
    now_iso = datetime.now(timezone.utc).isoformat()
    raw_districts = ingestion_service.get_districts_metadata()
    is_demo = (mode == "demo")
    if mode == "live":
        data_mode = "LIVE_MODEL"
    elif is_demo:
        data_mode = "DEMONSTRATION"
    else:
        data_mode = "CACHED_VERIFIED"

    district_features: List[DistrictMapFeature] = []
    for d in raw_districts:
        d_id = d["id"]

        # Derive indicator values
        last_updated_label = "28 Oct 2026 (fixture)" if is_demo else "Unavailable"
        if not is_demo:
            f_risk = d_risk = "pending"
            anomaly = spi = None
            is_avail = False
            quality = "data_pending"
            if d_id in ("gorakhpur", "mahoba"):
                info = ingestion_service.get_district_info(d_id)
                daily = ingestion_service.load_daily_rainfall(d_id, mode=mode)
                engine = FloodRiskEngine if d_id == "gorakhpur" else DroughtRiskEngine
                assessment = engine.evaluate(info, daily, mode=mode)
                indicators = {item.indicator_id: item.value for item in assessment.indicators}
                if d_id == "gorakhpur":
                    f_risk = assessment.risk_level
                    anomaly = indicators.get("flood_precip_7d_anomaly")
                else:
                    d_risk = assessment.risk_level
                    anomaly = indicators.get("drought_precip_90d_anomaly")
                    spi = indicators.get("drought_spi_3")
                is_avail = assessment.risk_level not in ("pending", "nodata")
                quality = "cached_assessment" if is_avail else "data_pending"
                if is_avail and not daily.empty and daily["rainfall_mm"].notna().any():
                    valid_dates = daily.loc[daily["rainfall_mm"].notna(), "date"]
                    last_updated_label = str(valid_dates.max())[:10]
        else:
            is_avail = True
            quality = "demo_reference"
            if d_id == "gorakhpur":
                f_risk = "high"
                d_risk = "low"
                anomaly = 65.0
                spi = 1.45
            elif d_id == "mahoba":
                f_risk = "low"
                d_risk = "moderate"
                anomaly = -58.0
                spi = -1.84
            elif d_id in ["kushinagar", "deoria"]:
                f_risk = "high"
                d_risk = "low"
                anomaly = 52.0
                spi = 1.38
            elif d_id in ["jhansi", "banda"]:
                f_risk = "low"
                d_risk = "moderate"
                anomaly = -42.0
                spi = -1.58
            elif d_id in ["prayagraj", "varanasi"]:
                f_risk = "moderate"
                d_risk = "low"
                anomaly = 29.0
                spi = 0.68
            else:
                f_risk = "low"
                d_risk = "low"
                anomaly = 4.0
                spi = 0.12

        is_polygon = False  # This response supplies centroid coordinates only.
        district_features.append(
            DistrictMapFeature(
                district_id=d["id"],
                name=d["name"],
                hindi_name=d["hindi_name"],
                latitude=d["lat"],
                longitude=d["lng"],
                elevation_m=d["elevation_m"],
                river_basin=d["river_basin"],
                is_pilot=d.get("is_pilot", False),
                flood_risk=f_risk,
                drought_risk=d_risk,
                rainfall_anomaly_pct=anomaly,
                spi3=spi,
                data_quality=quality,
                geometry_type="vector_polygon" if is_polygon else "centroid_point",
                geometry_available=is_polygon,
                is_data_available=is_avail,
                source_timestamp=last_updated_label,
                last_updated=last_updated_label,
            )
        )

    metadata = {
        "active_layer": layer,
        "coordinate_reference_system": "EPSG:4326 (WGS84)",
        "bounding_box": {
            "min_lat": 23.8,
            "max_lat": 30.5,
            "min_lng": 77.0,
            "max_lng": 84.8,
        },
        "elevation_source": "NASA SRTM 30m Digital Elevation Model",
        "precipitation_source": "Illustrative fixtures" if is_demo else "Cached point series; provenance pending independent validation",
    }

    geom_status = "centroid_coordinates_only"
    geom_avail = False
    disclaimer = "District centroid coordinates provided under WGS84. Hazard assessments are available only for the designated pilot and hazard; other values remain pending."

    return MapLayersResponse(
        layer_type=layer,
        generated_at=now_iso,
        data_mode=data_mode,
        is_demo_data=is_demo,
        geometry_status=geom_status,
        geometry_available=geom_avail,
        geometry_disclaimer=disclaimer,
        districts=district_features,
        metadata=metadata,
    )
