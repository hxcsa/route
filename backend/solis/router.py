"""
Solis Router: the core constrained shade optimizer.

Algorithm:
1. Find the fastest (shortest) route as baseline.
2. Generate K alternative routes using Yen's K-Shortest Paths.
3. Filter routes that exceed the user's max detour %.
4. Score remaining routes by shade coverage.
5. Return the shadiest route within the constraint.
"""
import networkx as nx
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

from solis.solar_engine import get_sun_position
from solis.shadow_math import get_shadow_polygon, segment_shade_fraction
from solis.graph_builder import get_road_graph, get_buildings
from shapely.geometry import box, Point as ShapelyPoint
import geopandas as gpd

try:
    import osmnx as ox
    HAS_OSMNX = True
except ImportError:
    HAS_OSMNX = False


# ─── Data Structures ───────────────────────────────────

class RouteCandidate:
    """Represents a route candidate with its metrics."""
    def __init__(self, nodes: List[int], distance_m: float, shade_score: float = 0.0, coords: List[List[float]] = None):
        self.nodes = nodes
        self.distance_m = distance_m
        self.shade_score = shade_score  # 0.0 = fully exposed, 1.0 = fully shaded
        self.coords = coords or []
    
    @property
    def distance_km(self) -> float:
        return self.distance_m / 1000
    
    def to_dict(self) -> dict:
        return {
            "nodes": self.nodes,
            "coords": self.coords,
            "distance_km": round(self.distance_km, 2),
            "shade_score": round(self.shade_score, 3),
        }


# ─── Core Algorithm ────────────────────────────────────

def find_optimal_route(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    time_of_day: datetime,
    max_detour_percent: float = 15.0,
    k_paths: int = 10,
    radius_m: int = 3000,
) -> Dict[str, Any]:
    """
    Find the shadiest route within max_detour_percent of the fastest route.
    
    Returns a dict with:
        - fastest_route: the shortest-distance route
        - optimal_route: the shadiest route within the detour constraint
        - candidates_evaluated: how many routes were scored
        - sun_position: altitude & azimuth at the given time
    """
    # 1. Get the road graph (MultiDiGraph from OSMnx)
    center_lat = (start_lat + end_lat) / 2
    center_lon = (start_lon + end_lon) / 2
    
    # Calculate a dynamic radius based on distance + a 2km padding
    import math
    dist_deg = math.sqrt((start_lat - end_lat)**2 + (start_lon - end_lon)**2)
    dist_m = dist_deg * 111000  # ~111km per degree
    dynamic_radius = int(dist_m / 2 + 2000)
    actual_radius_m = max(radius_m, dynamic_radius)
    actual_radius_m = min(actual_radius_m, 25000)  # Cap at 25km to prevent OOM
    
    G_multi = get_road_graph(center_lat, center_lon, actual_radius_m)
    
    # --- PROJECTION: Convert to metric system (UTM) for accurate shadow math ---
    # shadows are calculated in meters, so roads/buildings must be in meters too
    G_multi_proj = ox.project_graph(G_multi)
    
    # Convert MultiDiGraph → DiGraph (keep shortest edge between parallel edges)
    # Required for nx.shortest_simple_paths which doesn't support multigraphs
    G = nx.DiGraph()
    for u, v, data in G_multi_proj.edges(data=True):
        length = data.get("length", float('inf'))
        if G.has_edge(u, v):
            if length < G[u][v].get("length", float('inf')):
                G[u][v].update(data)
        else:
            G.add_edge(u, v, **data)
    # Copy node attributes (coordinates are now in UTM meters)
    for node, data in G_multi_proj.nodes(data=True):
        if node in G.nodes:
            G.nodes[node].update(data)
    
    # Get the CRS of the projected graph (needed for building projection)
    utm_crs = G_multi_proj.graph["crs"]
    
    # 2. Find nearest nodes to start/end
    # Project start/end coordinates to the same UTM system
    import geopandas as gpd
    from shapely.geometry import Point as ShapelyPoint
    pts = gpd.GeoSeries([ShapelyPoint(start_lon, start_lat), ShapelyPoint(end_lon, end_lat)], crs="EPSG:4326")
    pts_proj = pts.to_crs(utm_crs)
    start_x, start_y = pts_proj[0].x, pts_proj[0].y
    end_x, end_y = pts_proj[1].x, pts_proj[1].y
    
    start_node = _find_nearest_node(G, start_y, start_x)
    end_node = _find_nearest_node(G, end_y, end_x)
    
    if start_node == end_node:
        raise ValueError("Start and end points resolve to the same node. Try points further apart.")
    
    # 3. Find the fastest route (baseline)
    fastest_path = nx.shortest_path(G, start_node, end_node, weight="length")
    fastest_distance = _path_distance(G, fastest_path)
    
    # Get coordinates in WGS84 for the frontend
    # Since nodes in G now have UTM x,y, we need to map back to lat/lon for the UI
    fastest_coords = _get_route_coords_latlon(G_multi, fastest_path)
    fastest_route = RouteCandidate(fastest_path, fastest_distance, coords=fastest_coords)
    
    # 4. Generate K alternative routes (with high diversity)
    max_distance = fastest_distance * (1 + max_detour_percent / 100)
    candidates = _diverse_shortest_paths(G, start_node, end_node, k_paths, max_distance)
    
    # Always include the fastest route as a candidate
    candidates.insert(0, fastest_route)
    
    # 5. Get sun position and building data for shade scoring
    sun = get_sun_position(center_lat, center_lon, time_of_day)
    
    if sun["altitude"] <= 0:
        # Sun is below horizon — nighttime means 100% shade
        for c in candidates:
            c.shade_score = 1.0
        fastest_route.shade_score = 1.0
        
        return {
            "fastest_route": fastest_route.to_dict(),
            "balanced_route": fastest_route.to_dict(),
            "shadiest_route": fastest_route.to_dict(),
            "candidates_evaluated": len(candidates),
            "sun_position": sun,
            "message": "Sun is below the horizon. Enjoy the cool night ride!",
            "detour_percent": 0.0,
        }
    
    # 6. Get building data for shadow calculation
    buildings_gdf = get_buildings(center_lat, center_lon, actual_radius_m)
    # Project buildings to UTM
    buildings_gdf_proj = buildings_gdf.to_crs(utm_crs) if buildings_gdf is not None else None
    
    # 7. Score each candidate by shade coverage
    for candidate in candidates:
        candidate.shade_score = _score_route_shade(
            G, candidate.nodes, buildings_gdf_proj, sun
        )
        # Update coordinates to latlon for frontend (if not already done)
        if not candidate.coords:
            candidate.coords = _get_route_coords_latlon(G_multi, candidate.nodes)
    
    # 8. Also score the fastest route
    fastest_route.shade_score = candidates[0].shade_score
    
    # 9. Pick the candidate with the highest shade score overall (Shadiest)
    shadiest = max(candidates, key=lambda c: c.shade_score)
    
    # 10. Pick a balanced candidate (highest shade score within half the max detour)
    half_detour_distance = fastest_distance * (1 + (max_detour_percent / 2) / 100)
    balanced_candidates = [c for c in candidates if c.distance_m <= half_detour_distance]
    if not balanced_candidates:
        balanced_candidates = [fastest_route]
    balanced = max(balanced_candidates, key=lambda c: c.shade_score)
    
    return {
        "fastest_route": fastest_route.to_dict(),
        "balanced_route": balanced.to_dict(),
        "shadiest_route": shadiest.to_dict(),
        "candidates_evaluated": len(candidates),
        "sun_position": sun,
        "detour_percent": round((shadiest.distance_m / fastest_distance - 1) * 100, 1),
    }


# ─── Diverse Shortest Paths (Edge Penalty Variant) ──────

def _diverse_shortest_paths(
    G: nx.DiGraph,
    source: int,
    target: int,
    k: int,
    max_distance: float,
) -> List[RouteCandidate]:
    """
    Generate up to K diverse paths by iteratively penalizing the edges of 
    previously found paths. This forces the algorithm to explore physically 
    distinct streets rather than just parallel lanes.
    """
    candidates = []
    
    # We need a copy of the graph to modify edge weights safely
    G_penalty = G.copy()
    
    for i in range(k):
        try:
            # Find the shortest path on the current (possibly penalized) graph
            path = nx.shortest_path(G_penalty, source, target, weight="length")
            
            # Calculate the TRUE distance on the original, unpenalized graph
            true_dist = _path_distance(G, path)
            
            # If the true distance exceeds detour, we stop looking 
            # (or we could just skip this path, but typically longer paths keep getting longer)
            if true_dist > max_distance:
                # We'll just skip and try to penalize to find a shorter varied path?
                # Actually, adding penalty only increases path length, so if we exceed max_detour
                # on penalized graph, it's likely we're done here. Let's just break out.
                pass
            
            # Check if we already found this exact path (can happen despite penalties)
            if any(c.nodes == path for c in candidates):
                # We are stuck in a loop, break out
                break
                
            if true_dist <= max_distance:
                coords = _get_route_coords(G, path)
                candidates.append(RouteCandidate(path, true_dist, coords=coords))
            
            # Apply a harsh penalty (e.g., 2.5x) to the edges of the path we just found
            # This forces the NEXT iteration to avoid these streets if possible
            for u, v in zip(path[:-1], path[1:]):
                if G_penalty.has_edge(u, v):
                    # MultiDiGraph/DiGraph safe dictionary update
                    current_length = G_penalty[u][v].get('length', 1.0)
                    G_penalty[u][v]['length'] = current_length * 2.5
                    
        except nx.NetworkXNoPath:
            break
            
    return candidates


# ─── Shade Scoring ──────────────────────────────────────

def _score_route_shade(
    G: nx.Graph,
    path_nodes: List[int],
    buildings_gdf,
    sun: dict,
) -> float:
    """
    Score a route by its total shade coverage.
    
    For each edge in the path:
    1. Get the road segment coordinates.
    2. Find nearby buildings.
    3. Project their shadows.
    4. Calculate what % of the road segment is shaded.
    5. Weight by segment length.
    """
    total_length = 0.0
    shaded_length = 0.0
    
    for i in range(len(path_nodes) - 1):
        u, v = path_nodes[i], path_nodes[i + 1]
        
        # Get edge data
        edge_data = G.get_edge_data(u, v)
        if edge_data is None:
            continue
        
        # Handle multigraph (get first edge)
        if isinstance(edge_data, dict) and 0 in edge_data:
            edge_data = edge_data[0]
        
        seg_length = edge_data.get("length", 0)
        total_length += seg_length
        
        # Get node coordinates
        u_data = G.nodes[u]
        v_data = G.nodes[v]
        road_start = (u_data["x"], u_data["y"])  # (lon, lat) — we'll use as (x, y)
        road_end = (v_data["x"], v_data["y"])
        
        # Find nearby buildings (within ~100m of the segment)
        # Using spatial index (sindex) for performance improvement
        nearby = buildings_gdf.iloc[:0] if buildings_gdf is not None else []
        
        if buildings_gdf is not None and not buildings_gdf.empty:
            # Create a small bounding box/envelope for the segment + 0.001 deg buffer (~100m)
            minx = min(road_start[0], road_end[0]) - 0.001
            maxx = max(road_start[0], road_end[0]) + 0.001
            miny = min(road_start[1], road_end[1]) - 0.001
            maxy = max(road_start[1], road_end[1]) + 0.001
            
            # Query the spatial index
            possible_matches_index = buildings_gdf.sindex.query(
                box(minx, miny, maxx, maxy), predicate="intersects"
            )
            nearby = buildings_gdf.iloc[possible_matches_index]
        
        if len(nearby) == 0:
            continue
        
        # Build shadow polygons
        shadow_polys = []
        for _, bldg in nearby.iterrows():
            footprint_coords = list(bldg.geometry.exterior.coords) if hasattr(bldg.geometry, 'exterior') else []
            if not footprint_coords:
                continue
            
            shadow = get_shadow_polygon(
                building_footprint=footprint_coords,
                building_height=bldg["height_m"],
                sun_altitude=sun["altitude"],
                sun_azimuth=sun["azimuth"],
            )
            if shadow:
                shadow_polys.append(shadow)
        
        # Score this segment
        shade_frac = segment_shade_fraction(road_start, road_end, shadow_polys)
        shaded_length += seg_length * shade_frac
    
    if total_length == 0:
        return 0.0
    
    return shaded_length / total_length


# ─── Utilities ──────────────────────────────────────────

def _path_distance(G: nx.Graph, path: List[int]) -> float:
    """Calculate total distance of a path in meters."""
    total = 0.0
    for i in range(len(path) - 1):
        edge_data = G.get_edge_data(path[i], path[i + 1])
        if edge_data:
            if isinstance(edge_data, dict) and 0 in edge_data:
                edge_data = edge_data[0]
            total += edge_data.get("length", 0)
    return total



def _get_route_coords_latlon(G_wgs84: nx.Graph, path: List[int]) -> List[List[float]]:
    """
    Wrapper to ensure we extract WGS84 (lat/lon) coordinates 
    even if the main graph has been projected.
    """
    return _get_route_coords(G_wgs84, path)


def _get_route_coords(G: nx.Graph, path: List[int]) -> List[List[float]]:
    """Convert a sequence of node IDs into a sequence of [lat, lon] coordinates.
    Extracts true edge geometries (LineStrings) if available so the map follows curves.
    """
    coords = []
    
    if len(path) < 2:
        if path:
            data = G.nodes[path[0]]
            return [[data['y'], data['x']]]
        return []
        
    for i in range(len(path) - 1):
        u = path[i]
        v = path[i+1]
        
        edge_data = G.get_edge_data(u, v)
        if edge_data:
            # Handle MultiDiGraph vs DiGraph edge formatting
            if isinstance(edge_data, dict) and 0 in edge_data:
                attr = edge_data[0]
            else:
                attr = edge_data
                
            if 'geometry' in attr:
                # OSMnx provides a Shapely LineString for the actual street curve
                xs, ys = attr['geometry'].xy
                # Add all points except the last (to avoid duplicates at intersections)
                for x, y in zip(xs[:-1], ys[:-1]):
                    coords.append([y, x])
            else:
                # Fallback to straight line from u
                u_data = G.nodes[u]
                coords.append([u_data['y'], u_data['x']])
        else:
            u_data = G.nodes[u]
            coords.append([u_data['y'], u_data['x']])
            
    # Add the final node
    final_node = path[-1]
    final_data = G.nodes[final_node]
    coords.append([final_data['y'], final_data['x']])
    
    return coords


def _find_nearest_node(G: nx.Graph, lat: float, lon: float) -> int:
    """Find the nearest graph node to a lat/lon point (works with unprojected graphs)."""
    import math
    min_dist = float('inf')
    nearest = None
    for node, data in G.nodes(data=True):
        dx = data['x'] - lon
        dy = data['y'] - lat
        dist = math.sqrt(dx * dx + dy * dy)
        if dist < min_dist:
            min_dist = dist
            nearest = node
    return nearest
