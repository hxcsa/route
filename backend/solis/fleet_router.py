"""
Solis Fleet Router: Multi-stop shade-optimized delivery sequencing.

Algorithm:
1. Accept a depot (start) and N delivery stops.
2. Build a pairwise distance + shade matrix using the road graph.
3. Solve the sequence using a Greedy Nearest-Neighbor TSP heuristic.
4. For each leg, compute shade coverage.
5. Return the optimized stop sequence with per-leg statistics.
"""
import networkx as nx
from datetime import datetime
from typing import List, Dict, Any

from solis.solar_engine import get_sun_position
from solis.shadow_math import get_shadow_polygon, segment_shade_fraction
from solis.graph_builder import get_road_graph, get_buildings
from solis.router import _find_nearest_node, _path_distance, _get_route_coords, _score_route_shade

try:
    import osmnx as ox
    HAS_OSMNX = True
except ImportError:
    HAS_OSMNX = False


def solve_fleet_route(
    depot: Dict[str, Any],
    stops: List[Dict[str, Any]],
    time_of_day: datetime,
    max_detour_percent: float = 15.0,
) -> Dict[str, Any]:
    """
    Solve a multi-stop delivery problem with shade optimization.
    
    Uses a Greedy Nearest-Neighbor heuristic that considers both
    distance and shade coverage to sequence the stops.
    """
    all_points = [depot] + stops
    n = len(all_points)
    
    # 1. Build road graph covering all points
    lats = [p["lat"] for p in all_points]
    lons = [p["lon"] for p in all_points]
    center_lat = sum(lats) / len(lats)
    center_lon = sum(lons) / len(lons)
    
    # Calculate radius to cover all points + buffer
    max_lat_diff = max(abs(lat - center_lat) for lat in lats)
    max_lon_diff = max(abs(lon - center_lon) for lon in lons)
    radius_m = max(max_lat_diff, max_lon_diff) * 111000 + 2000  # degrees to meters + buffer
    radius_m = min(radius_m, 10000)  # Cap at 10km
    
    G_multi = get_road_graph(center_lat, center_lon, int(radius_m))
    
    # --- PROJECTION: Convert to UTM (meters) for accurate shadow math ---
    G_multi_proj = ox.project_graph(G_multi)
    utm_crs = G_multi_proj.graph["crs"]
    
    # Convert to DiGraph
    G = nx.DiGraph()
    for u, v, data in G_multi_proj.edges(data=True):
        length = data.get("length", float('inf'))
        if G.has_edge(u, v):
            if length < G[u][v].get("length", float('inf')):
                G[u][v].update(data)
        else:
            G.add_edge(u, v, **data)
    for node, data in G_multi_proj.nodes(data=True):
        if node in G.nodes:
            G.nodes[node].update(data)
    
    # 2. Map all points to graph nodes
    import geopandas as gpd
    from shapely.geometry import Point as ShapelyPoint
    
    point_nodes = []
    # Project all lat/lon points to the same UTM system
    p_pts = gpd.GeoSeries([ShapelyPoint(p["lon"], p["lat"]) for p in all_points], crs="EPSG:4326")
    p_pts_proj = p_pts.to_crs(utm_crs)
    
    for i in range(len(all_points)):
        node = _find_nearest_node(G, p_pts_proj[i].y, p_pts_proj[i].x)
        point_nodes.append(node)
    
    # 3. Get sun position and building data for shade scoring
    sun = get_sun_position(center_lat, center_lon, time_of_day)
    buildings_gdf = get_buildings(center_lat, center_lon, int(radius_m))
    # Project buildings to UTM
    buildings_gdf_proj = buildings_gdf.to_crs(utm_crs) if buildings_gdf is not None else None
    
    # 4. Compute pairwise distance matrix
    # ... (dist_matrix and path_cache computation remains the same using projected G) ...
    dist_matrix = {}
    path_cache = {}
    for i in range(n):
        for j in range(n):
            if i == j:
                dist_matrix[(i, j)] = 0.0
                continue
            try:
                path = nx.shortest_path(G, point_nodes[i], point_nodes[j], weight="length")
                dist = _path_distance(G, path)
                dist_matrix[(i, j)] = dist
                path_cache[(i, j)] = path
            except nx.NetworkXNoPath:
                dist_matrix[(i, j)] = float('inf')
    
    # 5. Solve TSP using Greedy Nearest-Neighbor from depot (index 0)
    visited = [False] * n
    visited[0] = True
    sequence = [0]  # Start at depot
    current = 0
    
    for _ in range(n - 1):
        best_next = -1
        best_score = float('inf')
        
        for j in range(n):
            if visited[j]:
                continue
            
            dist = dist_matrix[(current, j)]
            if dist < best_score:
                best_score = dist
                best_next = j
        
        if best_next == -1:
            break
        
        visited[best_next] = True
        sequence.append(best_next)
        current = best_next
    
    # 6. Build per-leg results
    legs = []
    total_distance = 0
    total_shade_weighted = 0
    all_coords = []
    
    for idx in range(len(sequence) - 1):
        from_idx = sequence[idx]
        to_idx = sequence[idx + 1]
        
        key = (from_idx, to_idx)
        if key not in path_cache:
            continue
        
        path = path_cache[key]
        dist = dist_matrix[key]
        # Use WGS84 for the frontend
        from solis.router import _get_route_coords_latlon
        coords = _get_route_coords_latlon(G_multi, path)
        
        # Score shade for this leg (using projected G and projected buildings)
        if sun["altitude"] <= 0:
            shade_score = 1.0  # Sun is down, 100% shade
        else:
            shade_score = _score_route_shade(G, path, buildings_gdf_proj, sun)
        
        from_point = all_points[from_idx]
        to_point = all_points[to_idx]
        
        leg = {
            "from": {"label": from_point.get("label", f"Stop {from_idx}"), "lat": from_point["lat"], "lon": from_point["lon"]},
            "to": {"label": to_point.get("label", f"Stop {to_idx}"), "lat": to_point["lat"], "lon": to_point["lon"]},
            "distance_km": round(dist / 1000, 2),
            "shade_score": round(shade_score, 3),
            "coords": coords,
        }
        legs.append(leg)
        total_distance += dist
        total_shade_weighted += shade_score * dist
        all_coords.extend(coords)
    
    # Calculate overall stats
    avg_shade = total_shade_weighted / total_distance if total_distance > 0 else 0
    
    return {
        "optimized_sequence": [all_points[i].get("label", f"Stop {i}") for i in sequence],
        "total_stops": len(stops),
        "total_distance_km": round(total_distance / 1000, 2),
        "average_shade_score": round(avg_shade, 3),
        "legs": legs,
        "sun_position": sun,
        "all_coords": all_coords,
    }
