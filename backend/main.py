"""
Project Solis V3 – FastAPI Entry Point

Endpoints:
  POST /api/v1/route             – Find the shadiest route within a detour constraint
  POST /api/v1/fleet-route       – Multi-stop shade-optimized fleet routing
  POST /api/v1/predict-departure – Predict the best departure time for max shade
  GET  /api/v1/geocode           – Geocode place names via Google Places
  GET  /api/v1/health            – Health check
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import requests

from solis.router import find_optimal_route
from solis.fleet_router import solve_fleet_route
from solis.departure_predictor import predict_best_departure

import os

# ─── Config ─────────────────────────────────────────────
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

app = FastAPI(
    title="Project Solis",
    description="Heat-Aware Constrained Route Optimizer – Commercial Edition",
    version="3.0.0",
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Request / Response Models ──────────────────────────

class RouteRequest(BaseModel):
    start_lat: float = Field(..., description="Start latitude")
    start_lon: float = Field(..., description="Start longitude")
    end_lat: float = Field(..., description="End latitude")
    end_lon: float = Field(..., description="End longitude")
    time_of_day: str = Field(
        ..., 
        description="ISO datetime string, e.g. '2025-07-15T14:00:00+03:00'"
    )
    max_detour_percent: float = Field(
        default=15.0,
        ge=0,
        le=50,
        description="Max allowed detour as % of fastest route"
    )
    k_paths: int = Field(
        default=10,
        ge=2,
        le=50,
        description="Number of alternative paths to evaluate"
    )


class RouteResponse(BaseModel):
    fastest_route: dict
    balanced_route: dict
    shadiest_route: dict
    candidates_evaluated: int
    sun_position: dict
    detour_percent: float = 0.0
    message: str = ""


class StopPoint(BaseModel):
    lat: float
    lon: float
    label: str = ""


class FleetRequest(BaseModel):
    depot: StopPoint = Field(..., description="Starting depot/location")
    stops: List[StopPoint] = Field(..., description="List of delivery stops")
    time_of_day: str = Field(..., description="ISO datetime string")
    max_detour_percent: float = Field(default=15.0, ge=0, le=50)


class DepartureRequest(BaseModel):
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    date: str = Field(..., description="Date in YYYY-MM-DD format")
    interval_minutes: int = Field(default=30, ge=15, le=120)
    start_hour: int = Field(default=6, ge=0, le=23)
    end_hour: int = Field(default=18, ge=1, le=24)


# ─── Endpoints ──────────────────────────────────────────

@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": "Project Solis V3"}


@app.post("/api/v1/route", response_model=RouteResponse)
async def get_route(req: RouteRequest):
    try:
        dt = datetime.fromisoformat(req.time_of_day)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, "Invalid time_of_day format. Use ISO 8601.")
    
    try:
        result = find_optimal_route(
            start_lat=req.start_lat,
            start_lon=req.start_lon,
            end_lat=req.end_lat,
            end_lon=req.end_lon,
            time_of_day=dt,
            max_detour_percent=req.max_detour_percent,
            k_paths=req.k_paths,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Routing failed: {str(e)}")
    
    return RouteResponse(**result)


@app.post("/api/v1/fleet-route")
async def fleet_route(req: FleetRequest):
    """Multi-stop fleet routing with shade optimization."""
    try:
        dt = datetime.fromisoformat(req.time_of_day)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, "Invalid time_of_day format.")
    
    try:
        depot = {"lat": req.depot.lat, "lon": req.depot.lon, "label": req.depot.label}
        stops = [{"lat": s.lat, "lon": s.lon, "label": s.label} for s in req.stops]
        result = solve_fleet_route(
            depot=depot,
            stops=stops,
            time_of_day=dt,
            max_detour_percent=req.max_detour_percent,
        )
        return result
    except Exception as e:
        raise HTTPException(500, f"Fleet routing failed: {str(e)}")


@app.post("/api/v1/predict-departure")
async def predict_departure(req: DepartureRequest):
    """Predict the best departure time for maximum shade coverage."""
    try:
        result = predict_best_departure(
            start_lat=req.start_lat,
            start_lon=req.start_lon,
            end_lat=req.end_lat,
            end_lon=req.end_lon,
            date_str=req.date,
            interval_minutes=req.interval_minutes,
            start_hour=req.start_hour,
            end_hour=req.end_hour,
        )
        return result
    except Exception as e:
        raise HTTPException(500, f"Departure prediction failed: {str(e)}")


@app.get("/api/v1/geocode")
async def geocode(q: str):
    """
    Geocode a text location using Google Places API.
    Falls back to Nominatim if Google fails.
    """
    if not q or len(q) < 3:
        return []
    
    # Try Google Places first
    try:
        url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
        params = {
            "query": q,
            "key": GOOGLE_API_KEY,
            "region": "iq",
        }
        resp = requests.get(url, params=params, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        
        if data.get("status") == "OK" and data.get("results"):
            results = []
            for item in data["results"][:5]:
                loc = item.get("geometry", {}).get("location", {})
                results.append({
                    "name": item.get("name", ""),
                    "lat": loc.get("lat", 0),
                    "lon": loc.get("lng", 0),
                    "display_name": item.get("formatted_address", "")
                })
            return results
    except Exception as e:
        print(f"Google geocoding failed, falling back to Nominatim: {e}")
    
    # Fallback: Nominatim
    try:
        url = "https://nominatim.openstreetmap.org/search"
        headers = {"User-Agent": "ProjectSolis/3.0"}
        params = {"q": q, "format": "json", "limit": 5}
        resp = requests.get(url, headers=headers, params=params, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return [{
            "name": item.get("name", ""),
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
            "display_name": item.get("display_name", "")
        } for item in data]
    except Exception as e:
        print(f"Nominatim geocoding also failed: {e}")
        return []
