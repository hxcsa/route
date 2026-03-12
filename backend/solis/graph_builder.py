"""
Graph Builder: fetches road network and building data from OpenStreetMap
using OSMnx and the Overpass API, then caches the result.
"""
import os
import pickle
import hashlib
from typing import Optional, Tuple

try:
    import osmnx as ox
    import geopandas as gpd
    HAS_OSMNX = True
except ImportError:
    HAS_OSMNX = False

CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", ".cache")


def _cache_key(lat: float, lon: float, radius: int) -> str:
    raw = f"{lat:.4f}_{lon:.4f}_{radius}"
    return hashlib.md5(raw.encode()).hexdigest()


def get_road_graph(center_lat: float, center_lon: float, radius_m: int = 2000):
    """
    Fetches the drivable road network around a center point.
    Returns a NetworkX MultiDiGraph (nodes = intersections, edges = roads).
    
    Results are cached to disk to avoid repeated API calls.
    """
    if not HAS_OSMNX:
        raise ImportError("osmnx is required. Install with: pip install osmnx")
    
    os.makedirs(CACHE_DIR, exist_ok=True)
    key = _cache_key(center_lat, center_lon, radius_m)
    cache_path = os.path.join(CACHE_DIR, f"graph_{key}.pkl")
    
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            return pickle.load(f)
    
    G = ox.graph_from_point(
        (center_lat, center_lon),
        dist=radius_m,
        network_type="drive",
    )
    
    with open(cache_path, "wb") as f:
        pickle.dump(G, f)
    
    return G


def get_buildings(center_lat: float, center_lon: float, radius_m: int = 2000):
    """
    Fetches building footprints and heights from OSM within a radius.
    
    Returns a GeoDataFrame with columns:
        - geometry: building footprint polygon (in lat/lon)
        - height: estimated height in meters
    """
    if not HAS_OSMNX:
        raise ImportError("osmnx is required. Install with: pip install osmnx")
    
    os.makedirs(CACHE_DIR, exist_ok=True)
    key = _cache_key(center_lat, center_lon, radius_m)
    cache_path = os.path.join(CACHE_DIR, f"buildings_{key}.pkl")
    
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            return pickle.load(f)
    
    tags = {"building": True}
    gdf = ox.features_from_point(
        (center_lat, center_lon),
        tags=tags,
        dist=radius_m,
    )
    
    # Extract or estimate heights
    if "height" in gdf.columns:
        gdf["height_m"] = gdf["height"].apply(_parse_height)
    else:
        gdf["height_m"] = None
    
    if "building:levels" in gdf.columns:
        gdf["height_m"] = gdf.apply(
            lambda row: row["height_m"] if row["height_m"] else 
                        _levels_to_height(row.get("building:levels")),
            axis=1,
        )
    
    # Default height for buildings with no data: 6m (typical 2-story)
    gdf["height_m"] = gdf["height_m"].fillna(6.0)
    
    result = gdf[["geometry", "height_m"]].copy()
    
    with open(cache_path, "wb") as f:
        pickle.dump(result, f)
    
    return result


def _parse_height(val) -> Optional[float]:
    """Parse OSM height tag (can be '10', '10 m', '10m', etc.)"""
    if val is None:
        return None
    try:
        return float(str(val).replace("m", "").strip())
    except (ValueError, TypeError):
        return None


def _levels_to_height(levels) -> Optional[float]:
    """Convert building:levels to height (assume 3m per floor)."""
    if levels is None:
        return None
    try:
        return float(str(levels)) * 3.0
    except (ValueError, TypeError):
        return None
