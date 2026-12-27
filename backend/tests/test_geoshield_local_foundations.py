"""
JalRakshak GeoShield — Phases 5–7 Synthetic Local Input Foundation Tests

ALL FIXTURES IN THIS FILE ARE SYNTHETIC (`synthetic: true`), WRITTEN TO `tmp_path`,
AND NEVER REPRESENT REAL POPULATIONS, HOSPITALS, SHELTERS, ROADS, OR HAZARDS.
"""

import json
from pathlib import Path

import pytest

from app.services.evacuation_service import EvacuationPlanningService
from app.services.gis_service import GISCatalogService
from app.services.human_impact_service import HumanImpactService


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


# Synthetic square footprint covering lng [83.30, 83.40], lat [26.70, 26.80]
_SYNTHETIC_AS_OF = "2026-10-15T12:00:00Z"
_SYNTHETIC_FOOTPRINT = {
    "type": "FeatureCollection",
    "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
    "synthetic": True,
    "features": [
        {
            "type": "Feature",
            "properties": {
                "hazard": "flood",
                "verified": True,
                "independently_validated": True,
                "valid_from": "2026-10-01T00:00:00Z",
                "valid_to": "2026-10-31T23:59:59Z",
                "source": "SYNTHETIC_FOOTPRINT",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[83.30, 26.70], [83.40, 26.70], [83.40, 26.80], [83.30, 26.80], [83.30, 26.70]]],
            },
        },
        {
            "type": "Feature",
            "properties": {"hazard": "flood", "verified": False, "source": "UNVERIFIED_FP"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[83.50, 26.70], [83.60, 26.70], [83.60, 26.80], [83.50, 26.80], [83.50, 26.70]]],
            },
        },
    ],
}


def test_missing_local_inputs_remain_unavailable(tmp_path: Path):
    impact = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood")
    assert impact.status == "data_unavailable"
    assert impact.affected_population is None
    assert impact.exposed_hospitals is None
    assert impact.exposed_roads_km is None
    assert impact.exposed_cropland_ha is None

    evac = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur")
    assert evac.status == "unavailable"
    assert evac.is_operational_route is False
    assert evac.closures_integrated is False
    assert evac.shelters == []
    assert evac.routes == []


def test_valid_synthetic_exposure_intersection_and_unverified_exclusion(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "exposure_assets.geojson",
        {
            "type": "FeatureCollection",
            "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
            "synthetic": True,
            "features": [
                # Half inside [83.35, 83.45] x [26.70, 26.80] -> 50% of 1000 = 500
                {
                    "type": "Feature",
                    "properties": {"asset_type": "population_zone", "population": 1000, "verified": True, "source": "SYNTHETIC_CENSUS"},
                    "geometry": {"type": "Polygon", "coordinates": [[[83.35, 26.70], [83.45, 26.70], [83.45, 26.80], [83.35, 26.80], [83.35, 26.70]]]},
                },
                # Half inside -> 50% of 200 = 100
                {
                    "type": "Feature",
                    "properties": {"asset_type": "household_cluster", "households": 200, "verified": True, "source": "SYNTHETIC_HH"},
                    "geometry": {"type": "Polygon", "coordinates": [[[83.35, 26.70], [83.45, 26.70], [83.45, 26.80], [83.35, 26.80], [83.35, 26.70]]]},
                },
                # Inside hospital (counted) + outside hospital (not counted) + unverified hospital (excluded)
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": True, "source": "SYNTHETIC_FAC"}, "geometry": {"type": "Point", "coordinates": [83.35, 26.75]}},
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": True, "source": "SYNTHETIC_FAC"}, "geometry": {"type": "Point", "coordinates": [83.90, 26.90]}},
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": False, "source": "UNVERIFIED_FAC"}, "geometry": {"type": "Point", "coordinates": [83.34, 26.74]}},
                # Verified school inside
                {"type": "Feature", "properties": {"asset_type": "school", "verified": True, "source": "SYNTHETIC_FAC"}, "geometry": {"type": "Point", "coordinates": [83.33, 26.73]}},
                # Road segment crossing half inside [83.35, 83.45] at lat 26.75 -> clipped [83.35, 83.40] (~4.96 km)
                {"type": "Feature", "properties": {"asset_type": "road_segment", "verified": True, "source": "SYNTHETIC_ROADS"}, "geometry": {"type": "LineString", "coordinates": [[83.35, 26.75], [83.45, 26.75]]}},
                # Cropland square wholly inside [83.31, 83.32] x [26.71, 26.72] (~110 ha)
                {"type": "Feature", "properties": {"asset_type": "cropland", "verified": True, "source": "SYNTHETIC_CROP"}, "geometry": {"type": "Polygon", "coordinates": [[[83.31, 26.71], [83.32, 26.71], [83.32, 26.72], [83.31, 26.72], [83.31, 26.71]]]}},
            ],
        },
    )

    result = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert result.status == "available"
    assert result.data_mode == "DEMONSTRATION"
    assert result.is_synthetic_input is True
    assert result.affected_population == 500
    assert result.exposed_households == 100
    assert result.exposed_hospitals == 1
    assert result.exposed_schools == 1
    assert result.exposed_roads_km == pytest.approx(4.96, abs=0.2)
    assert result.exposed_cropland_ha == pytest.approx(110.5, abs=5.0)
    # 1 unverified footprint + 1 unverified hospital = 2
    assert result.unverified_features_excluded == 2
    assert result.missing_datasets == []


def test_partial_exposure_keeps_absent_asset_types_none(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "exposure_assets.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": True, "source": "SYNTHETIC_FAC"}, "geometry": {"type": "Point", "coordinates": [83.35, 26.75]}},
            ],
        },
    )
    res = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert res.status == "partial"
    assert res.exposed_hospitals == 1
    assert res.affected_population is None
    assert res.exposed_roads_km is None
    assert res.exposed_cropland_ha is None


def test_incompatible_crs_rejected_across_gis_impact_and_evacuation(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    bad_crs_geojson = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:3857"}},
        "synthetic": True,
        "features": [
            {
                "type": "Feature",
                "properties": {"hazard": "flood", "verified": True, "source": "BAD_CRS"},
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]]},
            }
        ],
    }
    _write_json(d_dir / "hazard_footprint_flood.geojson", bad_crs_geojson)
    _write_json(d_dir / "exposure_assets.geojson", bad_crs_geojson)
    _write_json(d_dir / "shelters.json", {"crs": "EPSG:32644", "synthetic": True, "shelters": []})
    _write_json(d_dir / "road_graph.json", {"crs": "EPSG:3857", "synthetic": True, "nodes": [], "edges": []})

    gis = GISCatalogService(local_inputs_dir=tmp_path).build_catalog()
    assert gis.local_input_layers == []
    assert any("EPSG:3857" in err for err in gis.validation_errors)

    impact = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood")
    assert impact.status == "data_unavailable"
    assert any("EPSG:3857" in err for err in impact.validation_errors)

    evac = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur")
    assert evac.status == "unavailable"
    assert any("EPSG:32644" in err for err in evac.validation_errors)
    assert any("EPSG:3857" in err for err in evac.validation_errors)


def test_invalid_polygon_geometry_rejected_honestly(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    # Bowtie self-intersecting polygon (invalid)
    _write_json(
        d_dir / "hazard_footprint_flood.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "hazard": "flood",
                        "verified": True,
                        "independently_validated": True,
                        "valid_from": "2026-10-01T00:00:00Z",
                        "valid_to": "2026-10-31T23:59:59Z",
                        "source": "INVALID_GEOM",
                    },
                    "geometry": {"type": "Polygon", "coordinates": [[[83.3, 26.7], [83.4, 26.8], [83.4, 26.7], [83.3, 26.8], [83.3, 26.7]]]},
                }
            ],
        },
    )
    _write_json(d_dir / "exposure_assets.geojson", {"type": "FeatureCollection", "synthetic": True, "features": []})
    res = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert res.status == "data_unavailable"
    assert any("invalid" in err.lower() for err in res.validation_errors)


def test_evacuation_candidate_routing_avoids_closed_unverified_and_hazard_edges(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "shelters.json",
        {
            "crs": "EPSG:4326",
            "source": "SYNTHETIC_SHELTERS",
            "synthetic": True,
            "shelters": [
                {"shelter_id": "sh-verified", "name": "Synthetic Relief Center", "latitude": 26.90, "longitude": 83.50, "capacity": 120, "verified": True},
                {"shelter_id": "sh-unverified", "name": "Unverified Shelter", "latitude": 26.91, "longitude": 83.51, "capacity": 80, "verified": False},
            ],
        },
    )
    _write_json(
        d_dir / "road_graph.json",
        {
            "crs": "EPSG:4326",
            "source": "SYNTHETIC_ROADS",
            "synthetic": True,
            "nodes": [
                {"node_id": "origin", "latitude": 26.65, "longitude": 83.25, "verified": True},
                {"node_id": "detour", "latitude": 26.65, "longitude": 83.55, "verified": True},
                {"node_id": "mid_hazard", "latitude": 26.75, "longitude": 83.35, "verified": True},
                {"node_id": "shelter_node", "latitude": 26.90, "longitude": 83.50, "verified": True},
            ],
            "edges": [
                # Shorter direct edge crosses hazard footprint -> must be excluded
                {"edge_id": "e_haz", "from_node": "origin", "to_node": "mid_hazard", "distance_km": 1.0, "verified": True, "closed": False},
                # Closed edge -> must be excluded
                {"edge_id": "e_closed", "from_node": "origin", "to_node": "shelter_node", "distance_km": 2.0, "verified": True, "closed": True},
                # Unverified edge -> must be excluded
                {"edge_id": "e_unver", "from_node": "origin", "to_node": "shelter_node", "distance_km": 3.0, "verified": False, "closed": False},
                # Valid detour path outside footprint: origin -> detour -> shelter_node (total 8.5 km)
                {"edge_id": "e_d1", "from_node": "origin", "to_node": "detour", "distance_km": 4.0, "verified": True, "closed": False},
                {"edge_id": "e_d2", "from_node": "detour", "to_node": "shelter_node", "distance_km": 4.5, "verified": True, "closed": False},
            ],
        },
    )

    plan = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="origin", as_of=_SYNTHETIC_AS_OF)
    assert plan.status == "candidate_available"
    assert plan.data_mode == "DEMONSTRATION"
    assert plan.is_operational_route is False
    assert plan.closures_integrated is False
    assert plan.is_synthetic_input is True
    assert plan.unverified_shelters_excluded == 1
    assert plan.excluded_hazard_edges == 1
    assert plan.excluded_closed_edges == 1
    assert plan.excluded_unverified_edges == 1
    assert len(plan.shelters) == 1
    assert len(plan.routes) == 1
    assert plan.routes[0].path_node_ids == ["origin", "detour", "shelter_node"]
    assert plan.routes[0].distance_km == 8.5
    assert plan.routes[0].is_operational is False
    assert "NOT VERIFIED AS SAFE OR OFFICIAL" in plan.disclaimer


def test_evacuation_disconnected_graph_returns_unavailable(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(
        d_dir / "shelters.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "shelters": [
                {"shelter_id": "sh-1", "name": "Isolated Shelter", "latitude": 26.90, "longitude": 83.50, "capacity": 50, "verified": True},
            ],
        },
    )
    _write_json(
        d_dir / "road_graph.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "nodes": [
                {"node_id": "n1", "latitude": 26.70, "longitude": 83.30, "verified": True},
                {"node_id": "n2", "latitude": 26.90, "longitude": 83.50, "verified": True},
            ],
            "edges": [
                {"edge_id": "e1", "from_node": "n1", "to_node": "n2", "distance_km": 5.0, "verified": True, "closed": True},
            ],
        },
    )
    plan = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1")
    assert plan.status == "unavailable"
    assert plan.routes == []
    assert plan.excluded_closed_edges == 1
    assert any("No connected verified path" in err for err in plan.validation_errors)
    assert any(m.input_id == "hazard_footprint_exclusion" for m in plan.missing_inputs)


def test_human_impact_rejects_missing_invalid_unsourced_and_wrong_geometry(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "exposure_assets.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                # Missing population
                {"type": "Feature", "properties": {"asset_type": "population_zone", "verified": True, "source": "SYN"}, "geometry": {"type": "Polygon", "coordinates": [[[83.31, 26.71], [83.33, 26.71], [83.33, 26.73], [83.31, 26.73], [83.31, 26.71]]]}},
                # Non-numeric population (must not raise or become 0)
                {"type": "Feature", "properties": {"asset_type": "population_zone", "population": "bad", "verified": True, "source": "SYN"}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
                # Negative households
                {"type": "Feature", "properties": {"asset_type": "household_cluster", "households": -50, "verified": True, "source": "SYN"}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
                # Boolean households (must be rejected)
                {"type": "Feature", "properties": {"asset_type": "household_cluster", "households": True, "verified": True, "source": "SYN"}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
                # Unsourced hospital
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": True, "source": ""}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
                # Wrong geometry types
                {"type": "Feature", "properties": {"asset_type": "road_segment", "verified": True, "source": "SYN"}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
                {"type": "Feature", "properties": {"asset_type": "cropland", "verified": True, "source": "SYN"}, "geometry": {"type": "Point", "coordinates": [83.32, 26.72]}},
            ],
        },
    )

    res = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert res.status == "data_unavailable"
    assert res.verified_features_used == 0
    assert res.affected_population is None
    assert res.exposed_households is None
    assert res.exposed_hospitals is None
    assert res.exposed_roads_km is None
    assert res.exposed_cropland_ha is None
    assert len(res.validation_errors) >= 6


def test_evacuation_requires_explicit_origin_and_refuses_distant_shelter_snap(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(
        d_dir / "shelters.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "shelters": [
                # ~22 km away from road node (far beyond 1.0 km snap limit)
                {"shelter_id": "sh-far", "name": "Distant Shelter", "latitude": 26.95, "longitude": 83.70, "capacity": 100, "verified": True},
            ],
        },
    )
    _write_json(
        d_dir / "road_graph.json",
        {
            "crs": "EPSG:4326",
            "source": "SYNTHETIC_ROADS",
            "synthetic": True,
            "nodes": [
                {"node_id": "n1", "latitude": 26.75, "longitude": 83.50, "verified": True},
                {"node_id": "n2", "latitude": 26.76, "longitude": 83.51, "verified": True},
            ],
            "edges": [
                {"edge_id": "e1", "from_node": "n1", "to_node": "n2", "distance_km": 1.5, "verified": True, "closed": False},
            ],
        },
    )

    # 1. Missing origin must NOT silently choose n1
    no_origin = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur")
    assert no_origin.status == "unavailable"
    assert no_origin.origin_node_id is None
    assert no_origin.routes == []
    assert any("origin_node_id is required" in err for err in no_origin.validation_errors)
    assert any(m.input_id == "hazard_footprint_exclusion" for m in no_origin.missing_inputs)

    # 2. Explicit origin with distant shelter (>1.0 km) must NOT snap or invent a route
    far_plan = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1")
    assert far_plan.status == "unavailable"
    assert far_plan.origin_node_id == "n1"
    assert far_plan.routes == []
    assert any("exceeds 1.0 km snap limit" in err for err in far_plan.validation_errors)

    # 3. Missing hazard footprint disclosed even when a route IS computed
    _write_json(
        d_dir / "shelters.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "shelters": [
                {"shelter_id": "sh-near", "name": "Nearby Shelter", "latitude": 26.76, "longitude": 83.51, "capacity": 100, "verified": True},
            ],
        },
    )
    near_plan = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1")
    assert near_plan.status == "candidate_available"
    assert near_plan.is_operational_route is False
    assert "flood-edge exclusion was NOT performed" in near_plan.disclaimer
    assert any(m.input_id == "hazard_footprint_exclusion" for m in near_plan.missing_inputs)


def test_human_impact_requires_independent_validation_and_valid_time_window(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(
        d_dir / "exposure_assets.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                {
                    "type": "Feature",
                    "properties": {"asset_type": "population_zone", "population": 1000, "verified": True, "source": "SYN_POP"},
                    "geometry": {"type": "Polygon", "coordinates": [[[83.31, 26.71], [83.39, 26.71], [83.39, 26.79], [83.31, 26.79], [83.31, 26.71]]]},
                },
            ],
        },
    )

    # 1. verified=True WITHOUT independently_validated=True must be rejected
    _write_json(
        d_dir / "hazard_footprint_flood.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "hazard": "flood",
                        "verified": True,
                        "valid_from": "2026-10-01T00:00:00Z",
                        "valid_to": "2026-10-31T23:59:59Z",
                        "source": "SYN_UNVAL",
                    },
                    "geometry": {"type": "Polygon", "coordinates": [[[83.30, 26.70], [83.40, 26.70], [83.40, 26.80], [83.30, 26.80], [83.30, 26.70]]]},
                }
            ],
        },
    )
    unval = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert unval.status == "data_unavailable"
    assert unval.affected_population is None
    assert any("independent validation" in e.lower() for e in unval.validation_errors)

    # 2. Independently validated footprint evaluated outside its validity window must be rejected
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    expired = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of="2026-12-01T00:00:00Z")
    assert expired.status == "data_unavailable"
    assert expired.affected_population is None
    assert any("validity window" in e.lower() for e in expired.validation_errors)

    # 3. Malformed as_of rejected cleanly
    bad_ts = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of="not-a-date")
    assert bad_ts.status == "data_unavailable"
    assert any("as_of" in e for e in bad_ts.validation_errors)


def test_worldpop_pilot_and_fallback_integration(tmp_path: Path):
    # Real pilot gorakhpur has worldpop_population.geojson on disk, but no validated hazard footprint
    real_res = HumanImpactService().assess("gorakhpur", hazard="flood")
    assert real_res.status == "data_unavailable"
    assert real_res.affected_population is None
    assert all(m.input_id != "population_grid_census" for m in real_res.missing_datasets)
    assert any(m.input_id == "validated_hazard_footprint" for m in real_res.missing_datasets)
    assert any("WorldPop" in s for s in real_res.data_sources_used)

    # Fallback: exposure_assets.geojson has NO population_zone -> worldpop_population.geojson supplies population
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "exposure_assets.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "features": [
                {"type": "Feature", "properties": {"asset_type": "hospital", "verified": True, "source": "SYN_FAC"}, "geometry": {"type": "Point", "coordinates": [83.35, 26.75]}},
            ],
        },
    )
    _write_json(
        d_dir / "worldpop_population.geojson",
        {
            "type": "FeatureCollection",
            "synthetic": True,
            "source": "SYNTHETIC_WORLDPOP",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"asset_type": "population_zone", "population": 400.0, "verified": True, "source": "SYNTHETIC_WORLDPOP"},
                    "geometry": {"type": "Polygon", "coordinates": [[[83.35, 26.70], [83.45, 26.70], [83.45, 26.80], [83.35, 26.80], [83.35, 26.70]]]},
                }
            ],
        },
    )
    combined = HumanImpactService(local_inputs_dir=tmp_path).assess("gorakhpur", hazard="flood", as_of=_SYNTHETIC_AS_OF)
    assert combined.status == "partial"
    assert combined.exposed_hospitals == 1
    assert combined.affected_population == 200
    assert any("SYNTHETIC_WORLDPOP" in s for s in combined.data_sources_used)


def test_evacuation_ignores_expired_hazard_footprint_and_rejects_bad_as_of(tmp_path: Path):
    d_dir = tmp_path / "gorakhpur"
    _write_json(d_dir / "hazard_footprint_flood.geojson", _SYNTHETIC_FOOTPRINT)
    _write_json(
        d_dir / "shelters.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "shelters": [
                {"shelter_id": "sh-1", "name": "Shelter", "latitude": 26.75, "longitude": 83.45, "capacity": 50, "verified": True},
            ],
        },
    )
    _write_json(
        d_dir / "road_graph.json",
        {
            "crs": "EPSG:4326",
            "synthetic": True,
            "nodes": [
                {"node_id": "n1", "latitude": 26.75, "longitude": 83.25, "verified": True},
                {"node_id": "n2", "latitude": 26.75, "longitude": 83.45, "verified": True},
            ],
            "edges": [
                {"edge_id": "e1", "from_node": "n1", "to_node": "n2", "distance_km": 10.0, "verified": True, "closed": False},
            ],
        },
    )
    # Inside validity window -> edge excluded by flood footprint
    active = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1", as_of=_SYNTHETIC_AS_OF)
    assert active.status == "unavailable"
    assert active.excluded_hazard_edges == 1

    # Outside validity window -> expired footprint excluded, missing hazard footprint disclosed
    expired = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1", as_of="2026-12-15T00:00:00Z")
    assert expired.status == "candidate_available"
    assert expired.excluded_hazard_edges == 0
    assert any("validity window" in e.lower() for e in expired.validation_errors)

    bad = EvacuationPlanningService(local_inputs_dir=tmp_path).plan("gorakhpur", origin_node_id="n1", as_of="bad-date")
    assert bad.status == "unavailable"
    assert any("as_of" in e for e in bad.validation_errors)


def test_real_osm_pilot_layers_are_informational_only_and_never_official():
    catalog = GISCatalogService().build_catalog()
    by_id = {layer.layer_id: layer for layer in catalog.local_input_layers}

    for district in ("gorakhpur", "mahoba"):
        for stem in ("osm_roads_major", "osm_facilities"):
            key = f"{district}:{stem}"
            assert key in by_id, f"Missing {key} in GIS catalog"
            layer = by_id[key]
            assert layer.layer_role == "informational_osm"
            assert layer.is_informational_only is True
            assert layer.license == "ODbL-1.0"
            assert layer.attribution and "OpenStreetMap" in layer.attribution
            assert layer.retrieved_at
            assert layer.source_sha256 and len(layer.source_sha256) == 64
            assert layer.coverage_limitation
            assert layer.feature_count > 0

        # Ensure every single feature stays explicitly unverified / non-official
        roads_path = Path(__file__).resolve().parents[1] / "data" / "geoshield" / district / "osm_roads_major.geojson"
        roads_data = json.loads(roads_path.read_text(encoding="utf-8"))
        assert all(
            f["properties"]["verified"] is False
            and f["properties"]["passability_verified"] is False
            and f["properties"]["community_mapped"] is True
            for f in roads_data["features"]
        )
        fac_path = Path(__file__).resolve().parents[1] / "data" / "geoshield" / district / "osm_facilities.geojson"
        fac_data = json.loads(fac_path.read_text(encoding="utf-8"))
        assert all(
            f["properties"]["verified"] is False
            and f["properties"]["official_shelter"] is False
            and f["properties"]["community_mapped"] is True
            for f in fac_data["features"]
        )

        # OSM layers must NOT satisfy human impact or evacuation routing
        impact = HumanImpactService().assess(district, hazard="flood")
        assert impact.status == "data_unavailable"
        assert impact.affected_population is None
        assert impact.exposed_roads_km is None
        assert impact.exposed_hospitals is None

        evac = EvacuationPlanningService().plan(district, origin_node_id="origin")
        assert evac.status == "unavailable"
        assert evac.shelters == []
        assert evac.routes == []
        assert evac.is_operational_route is False
        assert evac.closures_integrated is False

    # road_network_graph MUST remain listed as missing
    assert any(m.input_id == "road_network_graph" for m in catalog.missing_layers)
