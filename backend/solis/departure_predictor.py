"""
Solis Departure Predictor: Temporal shade simulation engine.

Algorithm:
1. Accept a start/end pair and a date.
2. Simulate the route at regular intervals across the day (e.g., every 30 min).
3. For each time slot, compute the sun position and shade score.
4. Return a ranked timeline showing when shade coverage is highest.
5. Recommend the optimal departure time.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List

from solis.solar_engine import get_sun_position
from solis.shadow_math import segment_shade_fraction, get_shadow_polygon
from solis.graph_builder import get_road_graph, get_buildings
from solis.router import _find_nearest_node, _path_distance, _get_route_coords, _score_route_shade

import networkx as nx

try:
    import osmnx as ox
    HAS_OSMNX = True
except ImportError:
    HAS_OSMNX = False


def predict_best_departure(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    date_str: str,
    interval_minutes: int = 30,
    start_hour: int = 6,
    end_hour: int = 18,
) -> Dict[str, Any]:
    """
    Simulate route shade coverage across multiple time slots in a day.
    
    Returns a timeline of shade scores and the recommended departure time.
    """
    # Parse date
    date = datetime.strptime(date_str, "%Y-%m-%d")
    baghdad_tz = timezone(timedelta(hours=3))  # Baghdad is UTC+3
    
    # 1. Build road graph (only once — reused across all time slots)
    center_lat = (start_lat + end_lat) / 2
    center_lon = (start_lon + end_lon) / 2
    
    import math
    dist_deg = math.sqrt((start_lat - end_lat)**2 + (start_lon - end_lon)**2)
    dist_m = dist_deg * 111000
    dynamic_radius = int(dist_m / 2 + 2000)
    radius_m = min(max(3000, dynamic_radius), 25000)
    
    G_multi = get_road_graph(center_lat, center_lon, radius_m)
    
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
    
    # 2. Find the route (computed once; same path, different shade at different times)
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
        raise ValueError("Start and end points are too close together.")
    
    fastest_path = nx.shortest_path(G, start_node, end_node, weight="length")
    fastest_distance = _path_distance(G, fastest_path)
    fastest_coords = _get_route_coords(G, fastest_path)
    
    # 3. Get building data (computed once)
    buildings_gdf = get_buildings(center_lat, center_lon, radius_m)
    # Project buildings to UTM
    buildings_gdf_proj = buildings_gdf.to_crs(utm_crs) if buildings_gdf is not None else None
    
    # --- PERFORMANCE OPTIMIZATION: Pre-calculate Building Proximity ---
    # For each segment in the path, pre-identify which buildings are nearby.
    # This avoids querying the spatial index 24+ times for the same segments.
    from shapely.geometry import box
    
    segment_data = []
    for i in range(len(fastest_path) - 1):
        u, v = fastest_path[i], fastest_path[1+i]
        edge_data = G.get_edge_data(u, v)
        if edge_data is None: continue
        if isinstance(edge_data, dict) and 0 in edge_data: edge_data = edge_data[0]
        
        u_attr = G.nodes[u]
        v_attr = G.nodes[v]
        road_start = (u_attr["x"], u_attr["y"])
        road_end = (v_attr["x"], v_attr["y"])
        
        # Pre-filter buildings using spatial index
        nearby = buildings_gdf_proj.iloc[:0] if buildings_gdf_proj is not None else []
        if buildings_gdf_proj is not None and not buildings_gdf_proj.empty:
            minx = min(road_start[0], road_end[0]) - 0.001
            maxx = max(road_start[0], road_end[0]) + 0.001
            miny = min(road_start[1], road_end[1]) - 0.001
            maxy = max(road_start[1], road_end[1]) + 0.001
            
            indices = buildings_gdf_proj.sindex.query(box(minx, miny, maxx, maxy), predicate="intersects")
            nearby = buildings_gdf_proj.iloc[indices]
            
        segment_data.append({
            "start": road_start,
            "end": road_end,
            "length": edge_data.get("length", 0),
            "nearby_buildings": nearby
        })

    # 4. Simulate across time slots
    timeline = []
    best_slot = None
    best_shade = -1
    
    current_hour = start_hour
    while current_hour < end_hour:
        minutes = 0
        while minutes < 60:
            slot_time = date.replace(
                hour=current_hour,
                minute=minutes,
                second=0,
                tzinfo=baghdad_tz,
            )
            
            # Get sun position
            sun = get_sun_position(center_lat, center_lon, slot_time)
            
            if sun["altitude"] <= 0:
                shade_score = 1.0  # Sun is below horizon, nighttime is 100% shaded
            else:
                # Optimized scoring using pre-calculated segment data
                total_len = 0.0
                shaded_len = 0.0
                for seg in segment_data:
                    total_len += seg["length"]
                    if len(seg["nearby_buildings"]) == 0: continue
                    
                    shadow_polys = []
                    for _, bldg in seg["nearby_buildings"].iterrows():
                        footprint = list(bldg.geometry.exterior.coords) if hasattr(bldg.geometry, 'exterior') else []
                        if not footprint: continue
                        
                        shadow = get_shadow_polygon(
                            building_footprint=footprint,
                            building_height=bldg["height_m"],
                            sun_altitude=sun["altitude"],
                            sun_azimuth=sun["azimuth"],
                        )
                        if shadow: shadow_polys.append(shadow)
                    
                    if shadow_polys:
                        shaded_len += seg["length"] * segment_shade_fraction(seg["start"], seg["end"], shadow_polys)
                
                shade_score = shaded_len / total_len if total_len > 0 else 0.0
            
            slot_data = {
                "time": slot_time.strftime("%H:%M"),
                "datetime_iso": slot_time.isoformat(),
                "sun_altitude": round(sun["altitude"], 1),
                "sun_azimuth": round(sun["azimuth"], 1),
                "shade_score": round(shade_score, 3),
            }
            timeline.append(slot_data)
            
            if shade_score > best_shade:
                best_shade = shade_score
                best_slot = slot_data
            
            minutes += interval_minutes
            if minutes >= 60:
                break
        
        current_hour += 1
    
    # 5. Find worst time for comparison
    worst_slot = min(timeline, key=lambda x: x["shade_score"]) if timeline else None
    
    # 6. Build recommendation
    improvement = 0
    if worst_slot and best_slot:
        improvement = round((best_slot["shade_score"] - worst_slot["shade_score"]) * 100, 1)
    
    return {
        "route_distance_km": round(fastest_distance / 1000, 2),
        "timeline": timeline,
        "recommended_departure": best_slot,
        "worst_departure": worst_slot,
        "shade_improvement_pct": improvement,
        "recommendation": (
            f"Leave at {best_slot['time']} for {round(best_slot['shade_score']*100)}% shade coverage. "
            f"Avoid {worst_slot['time']} ({round(worst_slot['shade_score']*100)}% shade). "
            f"Improvement: +{improvement}% more shade."
        ) if best_slot and worst_slot else "Unable to compute recommendation.",
        "total_slots_simulated": len(timeline),
    }
