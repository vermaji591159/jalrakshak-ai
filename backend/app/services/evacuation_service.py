"""
JalRakshak GeoShield — Phase 7 Evacuation Planning Service (Non-Operational Candidate Routing)

Strict no-fabrication policy:
- Default when local shelters/road graph are absent remains 'unavailable' with empty lists.
- Never silently picks an arbitrary origin node: an explicit verified origin_node_id is required
  to compute candidate routes.
- Refuses to snap a shelter to a distant road node beyond max_shelter_snap_km (default 1.0 km).
- Discloses missing hazard footprint (hazard-edge exclusion not performed) and live closure gaps.
- Always reports is_operational_route=False and closures_integrated=False.
  Never labels any route as safe or official.
"""

import heapq
import math
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from shapely.geometry import LineString

from ..core.settings import AppSettings, get_settings
from ..schemas.geoshield import (
    EvacuationPlanResult,
    EvacuationRoute,
    EvacuationShelter,
    InputGap,
)
from .local_inputs import (
    haversine_km,
    load_json_file,
    load_verified_hazard_footprint,
    parse_utc_iso,
    validate_crs_4326,
)

DEFAULT_MAX_SHELTER_SNAP_KM = 1.0

_DEFAULT_MISSING_INPUTS: List[InputGap] = [
    InputGap(
        input_id="verified_shelter_registry",
        name="Official District Relief Shelter Registry (Coordinates & Capacity)",
        status="missing",
        impact="No verified shelter locations or capacities can be displayed or assigned.",
    ),
    InputGap(
        input_id="road_network_routing_graph",
        name="Verified Road Network Graph & Elevation Profiles",
        status="missing",
        impact="Candidate evacuation routes and distances cannot be computed.",
    ),
    InputGap(
        input_id="hazard_footprint_exclusion",
        name="Verified Flood Hazard Footprint for Edge Exclusion",
        status="missing",
        impact="Flood-intersecting road segments could not be screened out.",
    ),
    InputGap(
        input_id="live_hazard_closures",
        name="Active Flooded-Road & Bridge Closure Status",
        status="unintegrated",
        impact="Route passability during active emergencies cannot be verified.",
    ),
    InputGap(
        input_id="official_dm_evacuation_orders",
        name="Authoritative District Magistrate / SDRF Evacuation Orders",
        status="manual_only",
        impact="Evacuation triggers must come exclusively from official authorities.",
    ),
]

_OFFICIAL_GUIDANCE = (
    "Consult official District Magistrate (DM), UPSDMA (https://upsdma.up.nic.in), "
    "and NDMA emergency advisories for verified shelters and evacuation orders."
)


def _dijkstra(
    adj: Dict[str, List[Tuple[str, float]]],
    start_node: str,
    target_node: str,
) -> Optional[Tuple[float, List[str]]]:
    if start_node not in adj or target_node not in adj:
        return None
    if start_node == target_node:
        return 0.0, [start_node]
    dist: Dict[str, float] = {start_node: 0.0}
    prev: Dict[str, str] = {}
    heap: List[Tuple[float, str]] = [(0.0, start_node)]
    while heap:
        cur_d, u = heapq.heappop(heap)
        if cur_d > dist.get(u, float("inf")):
            continue
        if u == target_node:
            path = [target_node]
            while path[-1] != start_node:
                path.append(prev[path[-1]])
            path.reverse()
            return cur_d, path
        for v, w in adj.get(u, []):
            nd = cur_d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))
    return None


class EvacuationPlanningService:
    """Computes non-operational candidate routes from supplied verified local graph/shelters."""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        local_inputs_dir: Optional[Path] = None,
        max_shelter_snap_km: float = DEFAULT_MAX_SHELTER_SNAP_KM,
    ):
        self._settings = settings or get_settings()
        self._local_inputs_dir = local_inputs_dir
        self._max_shelter_snap_km = max_shelter_snap_km

    def plan(
        self,
        location: str,
        origin_node_id: Optional[str] = None,
        as_of: Optional[str] = None,
    ) -> EvacuationPlanResult:
        clean_id = location.strip().lower().replace("district-", "")
        clean_origin_req = origin_node_id.strip() if isinstance(origin_node_id, str) and origin_node_id.strip() else None

        base_dir = (self._local_inputs_dir or (self._settings.data_dir / "geoshield")) / clean_id
        shelters_path = base_dir / "shelters.json"
        graph_path = base_dir / "road_graph.json"
        footprint_path = base_dir / "hazard_footprint_flood.geojson"

        errors: List[str] = []
        as_of_dt = None
        if as_of is not None and as_of.strip():
            as_of_dt = parse_utc_iso(as_of)
            if as_of_dt is None:
                errors.append(f"Invalid as_of UTC ISO-8601 timestamp: '{as_of}'.")
                return EvacuationPlanResult(
                    location_id=clean_id,
                    status="unavailable",
                    data_mode="DATA_PENDING",
                    is_operational_route=False,
                    closures_integrated=False,
                    is_synthetic_input=False,
                    origin_node_id=None,
                    shelters=[],
                    routes=[],
                    validation_errors=errors,
                    missing_inputs=list(_DEFAULT_MISSING_INPUTS),
                    official_guidance=_OFFICIAL_GUIDANCE,
                    disclaimer=(
                        "Automated evacuation routing is unavailable because the supplied as_of "
                        "timestamp could not be parsed as UTC ISO-8601."
                    ),
                )

        sources: Set[str] = set()
        is_synthetic = False
        unverified_shelters = 0
        excluded_unverified_edges = 0
        excluded_closed_edges = 0
        excluded_hazard_edges = 0

        verified_shelters: List[EvacuationShelter] = []
        if shelters_path.exists():
            sh_payload, sh_err = load_json_file(shelters_path, shelters_path.name)
            if sh_err or sh_payload is None:
                errors.append(sh_err or f"{shelters_path.name}: unreadable.")
            else:
                is_synthetic = is_synthetic or bool(sh_payload.get("synthetic", False))
                crs_ok, crs_err = validate_crs_4326(sh_payload, shelters_path.name)
                if not crs_ok:
                    if crs_err:
                        errors.append(crs_err)
                else:
                    if sh_payload.get("source"):
                        sources.add(str(sh_payload["source"]))
                    for raw_s in sh_payload.get("shelters") or []:
                        if not raw_s.get("verified", False):
                            unverified_shelters += 1
                            continue
                        try:
                            lat = float(raw_s["latitude"])
                            lng = float(raw_s["longitude"])
                            if not (math.isfinite(lat) and math.isfinite(lng)):
                                raise ValueError("non-finite coordinates")
                            cap = raw_s.get("capacity")
                            cap_int = int(cap) if (cap is not None and not isinstance(cap, bool)) else None
                            verified_shelters.append(
                                EvacuationShelter(
                                    shelter_id=str(raw_s["shelter_id"]),
                                    name=str(raw_s["name"]),
                                    latitude=lat,
                                    longitude=lng,
                                    capacity=cap_int if (cap_int is None or cap_int >= 0) else None,
                                    source=str(raw_s.get("source") or sh_payload.get("source") or "local_registry"),
                                    verified=True,
                                )
                            )
                        except (KeyError, TypeError, ValueError):
                            errors.append(f"{shelters_path.name}: invalid shelter record skipped.")

        verified_nodes: Dict[str, Tuple[float, float]] = {}
        adj: Dict[str, List[Tuple[str, float]]] = {}
        graph_source = "local_road_graph"
        footprint_geom, fp_meta = load_verified_hazard_footprint(
            footprint_path,
            expected_hazard="flood",
            as_of=as_of_dt,
        )
        errors.extend(fp_meta["errors"])
        is_synthetic = is_synthetic or bool(fp_meta["is_synthetic"])
        sources.update(fp_meta["sources"])

        if graph_path.exists():
            gr_payload, gr_err = load_json_file(graph_path, graph_path.name)
            if gr_err or gr_payload is None:
                errors.append(gr_err or f"{graph_path.name}: unreadable.")
            else:
                is_synthetic = is_synthetic or bool(gr_payload.get("synthetic", False))
                crs_ok, crs_err = validate_crs_4326(gr_payload, graph_path.name)
                if not crs_ok:
                    if crs_err:
                        errors.append(crs_err)
                else:
                    graph_source = str(gr_payload.get("source") or "local_road_graph")
                    sources.add(graph_source)
                    for raw_n in gr_payload.get("nodes") or []:
                        if not raw_n.get("verified", False):
                            continue
                        try:
                            nid = str(raw_n["node_id"])
                            lat = float(raw_n["latitude"])
                            lng = float(raw_n["longitude"])
                            if not (math.isfinite(lat) and math.isfinite(lng)):
                                raise ValueError("non-finite coordinates")
                            verified_nodes[nid] = (lat, lng)
                            adj.setdefault(nid, [])
                        except (KeyError, TypeError, ValueError):
                            errors.append(f"{graph_path.name}: invalid node record skipped.")

                    for raw_e in gr_payload.get("edges") or []:
                        if not raw_e.get("verified", False):
                            excluded_unverified_edges += 1
                            continue
                        if raw_e.get("closed", False):
                            excluded_closed_edges += 1
                            continue
                        try:
                            u = str(raw_e["from_node"])
                            v = str(raw_e["to_node"])
                            dist_km = float(raw_e["distance_km"])
                            if not math.isfinite(dist_km) or dist_km < 0:
                                raise ValueError("invalid distance")
                        except (KeyError, TypeError, ValueError):
                            errors.append(f"{graph_path.name}: invalid edge record skipped.")
                            continue
                        if u not in verified_nodes or v not in verified_nodes:
                            excluded_unverified_edges += 1
                            continue
                        if footprint_geom is not None:
                            u_lat, u_lng = verified_nodes[u]
                            v_lat, v_lng = verified_nodes[v]
                            seg = LineString([(u_lng, u_lat), (v_lng, v_lat)])
                            if seg.intersects(footprint_geom):
                                excluded_hazard_edges += 1
                                continue
                        adj.setdefault(u, []).append((v, dist_km))
                        if raw_e.get("bidirectional", True):
                            adj.setdefault(v, []).append((u, dist_km))

        missing: List[InputGap] = [
            m for m in _DEFAULT_MISSING_INPUTS
            if not (
                (m.input_id == "verified_shelter_registry" and verified_shelters)
                or (m.input_id == "road_network_routing_graph" and verified_nodes)
                or (m.input_id == "hazard_footprint_exclusion" and footprint_geom is not None)
            )
        ]

        routes: List[EvacuationRoute] = []
        chosen_origin: Optional[str] = None
        if verified_shelters and verified_nodes:
            if clean_origin_req is None:
                errors.append(
                    "Explicit verified origin_node_id is required to compute candidate routes; "
                    "no default origin node is assumed."
                )
            elif clean_origin_req not in verified_nodes:
                errors.append(
                    f"Requested origin_node_id '{clean_origin_req}' is missing or unverified in the road graph."
                )
            else:
                chosen_origin = clean_origin_req
                for sh in verified_shelters:
                    nearest_node = min(
                        verified_nodes.keys(),
                        key=lambda nid: haversine_km(
                            sh.latitude, sh.longitude, verified_nodes[nid][0], verified_nodes[nid][1]
                        ),
                    )
                    snap_km = haversine_km(
                        sh.latitude, sh.longitude, verified_nodes[nearest_node][0], verified_nodes[nearest_node][1]
                    )
                    if snap_km > self._max_shelter_snap_km:
                        errors.append(
                            f"Shelter '{sh.shelter_id}' is {snap_km:.2f} km from nearest verified road node "
                            f"(exceeds {self._max_shelter_snap_km:.1f} km snap limit); no route generated."
                        )
                        continue
                    res = _dijkstra(adj, chosen_origin, nearest_node)
                    if res is None:
                        continue
                    dist_km, path_nodes = res
                    routes.append(
                        EvacuationRoute(
                            route_id=f"cand-{chosen_origin}-to-{sh.shelter_id}",
                            origin_label=chosen_origin,
                            destination_shelter_id=sh.shelter_id,
                            distance_km=round(dist_km, 2),
                            path_node_ids=path_nodes,
                            source=graph_source,
                            verified=True,
                            is_operational=False,
                        )
                    )
                if not routes and not any("snap limit" in e for e in errors):
                    errors.append(
                        f"No connected verified path found from '{chosen_origin}' to any verified shelter "
                        "after excluding closed, unverified, and hazard-intersecting edges."
                    )

        if routes:
            status = "candidate_available"
            data_mode = "DEMONSTRATION" if is_synthetic else "CACHED_VERIFIED"
            hazard_note = (
                "No verified hazard footprint supplied; flood-edge exclusion was NOT performed. "
                if footprint_geom is None
                else ""
            )
            disclaimer = (
                "NON-OPERATIONAL CANDIDATE ROUTES ONLY — NOT VERIFIED AS SAFE OR OFFICIAL. "
                + ("SYNTHETIC TEST INPUT — NOT REAL SHELTERS OR ROADS. " if is_synthetic else "")
                + hazard_note
                + "Live road/bridge closures and DM evacuation orders are NOT integrated."
            )
        else:
            status = "unavailable"
            data_mode = "DATA_PENDING"
            disclaimer = (
                "Automated evacuation routing and shelter recommendations are unavailable because "
                "verified shelter registries, explicit origin node, connected road networks, or live closure feeds "
                "are missing or invalid. Zero shelter locations or routes have been fabricated."
            )

        return EvacuationPlanResult(
            location_id=clean_id,
            status=status,
            data_mode=data_mode,
            is_operational_route=False,
            closures_integrated=False,
            is_synthetic_input=is_synthetic,
            origin_node_id=chosen_origin,
            unverified_shelters_excluded=unverified_shelters,
            excluded_unverified_edges=excluded_unverified_edges,
            excluded_closed_edges=excluded_closed_edges,
            excluded_hazard_edges=excluded_hazard_edges,
            shelters=verified_shelters,
            routes=routes,
            data_sources_used=sorted(sources),
            validation_errors=errors,
            missing_inputs=missing,
            official_guidance=_OFFICIAL_GUIDANCE,
            disclaimer=disclaimer,
        )
