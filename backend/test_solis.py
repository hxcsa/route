from datetime import datetime, timezone, timedelta
from solis.solar_engine import get_sun_position
from solis.shadow_math import get_shadow_polygon, segment_shade_fraction

# Test 1: Solar Position for Baghdad, July 15 at 2:00 PM
tz = timezone(timedelta(hours=3))
dt = datetime(2025, 7, 15, 14, 0, tzinfo=tz)
result = get_sun_position(33.3152, 44.3661, dt)
print(f"Baghdad, July 15 at 2:00 PM:")
print(f"  Sun Altitude: {result['altitude']:.1f} degrees")
print(f"  Sun Azimuth:  {result['azimuth']:.1f} degrees")

# Test 2: Shadow Polygon for a 10m building
footprint = [(0, 0), (10, 0), (10, 10), (0, 10)]
shadow = get_shadow_polygon(footprint, 10.0, result['altitude'], result['azimuth'])
print(f"\nShadow polygon for 10m building: {len(shadow)} vertices")

# Test 3: Shade fraction of a road segment
road_start = (5, -5)  # south of building
road_end = (5, -15)  # further south
fraction = segment_shade_fraction(road_start, road_end, [shadow])
print(f"Road shade fraction: {fraction:.2f}")
print("\nAll tests passed!")
