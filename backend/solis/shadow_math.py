"""
Shadow Math: projects building shadows onto road segments
to determine what percentage of a road is shaded at a given time.
"""
import math
from typing import List, Tuple

# Type aliases
Point = Tuple[float, float]  # (x, y) in meters (projected coordinates)
Segment = Tuple[Point, Point]  # road segment from A to B


def get_shadow_polygon(
    building_footprint: List[Point],
    building_height: float,
    sun_altitude: float,
    sun_azimuth: float,
) -> List[Point]:
    """
    Given a building's footprint (polygon), height, and the sun's position,
    compute the shadow polygon cast by the building on the ground.
    
    Each vertex of the building footprint is projected along the shadow vector
    by a distance proportional to the building height.
    
    Returns shadow polygon as a list of (x, y) points.
    """
    if sun_altitude <= 0:
        # Sun is below horizon — no useful shadow
        return []
    
    shadow_length = building_height / math.tan(math.radians(sun_altitude))
    
    # Shadow direction: opposite of where the sun is
    shadow_azimuth_rad = math.radians((sun_azimuth + 180) % 360)
    
    # dx, dy in projected coordinate space (meters)
    dx = shadow_length * math.sin(shadow_azimuth_rad)
    dy = shadow_length * math.cos(shadow_azimuth_rad)
    
    # Shadow polygon = building footprint UNION projected footprint
    # Simplified: just the projected vertices (this creates the shadow outline)
    shadow_vertices = [(x + dx, y + dy) for x, y in building_footprint]
    
    # Full shadow polygon = original footprint + projected footprint
    # (The actual shadow is the convex hull of both, but for scoring
    #  we just need to check if road segments fall inside)
    return building_footprint + shadow_vertices


def segment_shade_fraction(
    road_start: Point,
    road_end: Point,
    shadow_polygons: List[List[Point]],
    num_samples: int = 10,
) -> float:
    """
    Estimates what fraction of a road segment is shaded.
    
    Uses point sampling: divides the segment into `num_samples` evenly
    spaced points and checks how many fall inside any shadow polygon.
    
    Returns a float between 0.0 (fully exposed) and 1.0 (fully shaded).
    """
    if not shadow_polygons:
        return 0.0
    
    shaded_count = 0
    for i in range(num_samples):
        t = i / max(num_samples - 1, 1)
        px = road_start[0] + t * (road_end[0] - road_start[0])
        py = road_start[1] + t * (road_end[1] - road_start[1])
        
        for polygon in shadow_polygons:
            if _point_in_polygon(px, py, polygon):
                shaded_count += 1
                break  # no need to check other polygons for this point
    
    return shaded_count / num_samples


def _point_in_polygon(px: float, py: float, polygon: List[Point]) -> bool:
    """
    Ray-casting algorithm to check if a point is inside a polygon.
    """
    n = len(polygon)
    inside = False
    
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        
        if ((yi > py) != (yj > py)) and \
           (px < (xj - xi) * (py - yi) / (yj - yi + 1e-10) + xi):
            inside = not inside
        j = i
    
    return inside
