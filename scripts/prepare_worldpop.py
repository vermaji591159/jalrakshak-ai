"""Extract modeled WorldPop population cells for the pilot boundaries.

Usage: python scripts/prepare_worldpop.py /path/to/india_population.tif
Requires rasterio and shapely. Source URL and limitations are documented in
docs/REAL_DATA_INTEGRATION.md. Does not create hazard footprints or routes.
"""
import hashlib
import math
from rasterio.windows import Window
import json
import sys
from pathlib import Path

import rasterio
from rasterio.windows import from_bounds
from shapely.geometry import box, shape, mapping

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ("WorldPop R2024B v1, 2025 constrained, 1 km, UN-adjusted modeled population; "
          "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2024B/2025/IND/v1/"
          "1km_ua/constrained/ind_pop_2025_CN_1km_R2024B_UA_v1.tif")


def prepare(raster_path):
    digest = hashlib.sha256(Path(raster_path).read_bytes()).hexdigest()
    with rasterio.open(raster_path) as raster:
        if raster.crs.to_epsg() != 4326:
            raise ValueError("Expected WGS84 raster")
        for district in ("gorakhpur", "mahoba"):
            boundary = json.loads((ROOT / "backend/data/boundaries" / f"district-{district}.geojson").read_text())
            district_geom = shape(boundary["geometry"])
            if not district_geom.is_valid:
                raise ValueError(f"Invalid boundary: {district}")
            raw = from_bounds(*district_geom.bounds, transform=raster.transform)
            col, row = math.floor(raw.col_off), math.floor(raw.row_off)
            window = Window(col, row, math.ceil(raw.col_off + raw.width) - col,
                            math.ceil(raw.row_off + raw.height) - row)
            values = raster.read(1, window=window, masked=True)
            transform = raster.window_transform(window)
            features = []
            total = 0.0
            for row in range(values.shape[0]):
                for col in range(values.shape[1]):
                    value = values[row, col]
                    if bool(getattr(value, "mask", False)):
                        continue
                    count = float(value)
                    if not __import__("math").isfinite(count) or count < 0:
                        continue
                    x0, y0 = transform * (col, row)
                    x1, y1 = transform * (col + 1, row + 1)
                    cell = box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
                    clipped = cell.intersection(district_geom)
                    if clipped.is_empty or clipped.area <= 0:
                        continue
                    # Uniform within-cell distribution assumption at boundary edges.
                    estimate = count * clipped.area / cell.area
                    total += estimate
                    features.append({"type": "Feature", "geometry": mapping(clipped),
                        "properties": {"asset_type": "population_zone", "population": round(estimate, 5),
                        "verified": True, "source": SOURCE, "value_type": "modeled_estimate"}})
            out = ROOT / "backend/data/geoshield" / district
            out.mkdir(parents=True, exist_ok=True)
            payload = {"type": "FeatureCollection", "synthetic": False,
                "source": SOURCE, "source_sha256": digest, "year": 2025,
                "boundary_source": boundary.get("properties", {}).get("source"),
                "method": "WorldPop cells clipped to mapped district boundary; area-proportional allocation at edges",
                "features": features}
            (out / "worldpop_population.geojson").write_text(json.dumps(payload, separators=(",", ":")))
            print(district, len(features), round(total), digest)


if __name__ == "__main__":
    prepare(sys.argv[1])
