"""
Solar Engine: calculates the sun's position (altitude and azimuth)
for a given location and datetime using pysolar.
"""
from datetime import datetime, timezone
import math

# pysolar requires timezone-aware datetimes
try:
    from pysolar.solar import get_altitude, get_azimuth
    USE_PYSOLAR = True
except ImportError:
    USE_PYSOLAR = False


def get_sun_position(lat: float, lon: float, dt: datetime) -> dict:
    """
    Returns the sun's altitude (degrees above horizon) and azimuth
    (degrees clockwise from North) for a given location and time.
    
    Args:
        lat: Latitude in degrees
        lon: Longitude in degrees
        dt: Timezone-aware datetime. If naive, UTC is assumed.
        
    Returns:
        dict with keys: altitude, azimuth (both in degrees)
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    
    if USE_PYSOLAR:
        altitude = get_altitude(lat, lon, dt)
        azimuth = get_azimuth(lat, lon, dt)
    else:
        # Fallback: simplified solar position model
        # Good enough for demonstration / when pysolar isn't installed
        altitude, azimuth = _approximate_sun_position(lat, lon, dt)
    
    return {
        "altitude": altitude,  # degrees above horizon (0 = horizon, 90 = directly overhead)
        "azimuth": azimuth,    # degrees clockwise from North
    }


def _approximate_sun_position(lat: float, lon: float, dt: datetime) -> tuple:
    """
    Approximate solar position using basic astronomical formulas.
    Accurate enough for shadow heuristics.
    """
    # Day of year
    day_of_year = dt.timetuple().tm_yday
    
    # Solar declination (angle of sun relative to equator)
    declination = 23.45 * math.sin(math.radians((360 / 365) * (day_of_year - 81)))
    
    # Hour angle (how far the sun has moved from solar noon)
    # Solar noon is approximately when the sun is due south (northern hemisphere)
    hour = dt.hour + dt.minute / 60 + dt.second / 3600
    # Correct for longitude (15 degrees per hour offset from the timezone meridian)
    solar_hour = hour + (lon / 15)  # simplified
    hour_angle = 15 * (solar_hour - 12)  # degrees from solar noon
    
    # Solar altitude
    lat_rad = math.radians(lat)
    dec_rad = math.radians(declination)
    ha_rad = math.radians(hour_angle)
    
    sin_alt = (math.sin(lat_rad) * math.sin(dec_rad) +
               math.cos(lat_rad) * math.cos(dec_rad) * math.cos(ha_rad))
    altitude = math.degrees(math.asin(max(-1, min(1, sin_alt))))
    
    # Solar azimuth
    cos_az = ((math.sin(dec_rad) - math.sin(lat_rad) * sin_alt) /
              (math.cos(lat_rad) * math.cos(math.radians(altitude)) + 1e-10))
    azimuth = math.degrees(math.acos(max(-1, min(1, cos_az))))
    
    if hour_angle > 0:
        azimuth = 360 - azimuth  # afternoon: sun is in the west
    
    return altitude, azimuth
