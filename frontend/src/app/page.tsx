"use client";

import React, { useState, useMemo } from "react";
import dynamic from "next/dynamic";
import "./solis.css";
import GeocodeInput from "./GeocodeInput";

import type { MapViewProps } from "./MapView";

// Dynamically import the map component
const MapView = dynamic<MapViewProps>(() => import("./MapView"), { ssr: false });

interface RouteData {
  distance_km: number;
  shade_score: number;
  nodes: number[];
  coords: [number, number][];
}

interface RouteResult {
  fastest_route: RouteData;
  balanced_route: RouteData;
  shadiest_route: RouteData;
  candidates_evaluated: number;
  sun_position: { altitude: number; azimuth: number };
  detour_percent: number;
  message?: string;
}

interface FleetLeg {
  from: { label: string; lat: number; lon: number };
  to: { label: string; lat: number; lon: number };
  distance_km: number;
  shade_score: number;
  coords: [number, number][];
}

interface FleetResult {
  optimized_sequence: string[];
  total_stops: number;
  total_distance_km: number;
  average_shade_score: number;
  legs: FleetLeg[];
  sun_position: { altitude: number; azimuth: number };
  all_coords: [number, number][];
}

interface DepartureSlot {
  time: string;
  datetime_iso: string;
  sun_altitude: number;
  sun_azimuth: number;
  shade_score: number;
}

interface DepartureResult {
  route_distance_km: number;
  timeline: DepartureSlot[];
  recommended_departure: DepartureSlot;
  worst_departure: DepartureSlot;
  shade_improvement_pct: number;
  recommendation: string;
  total_slots_simulated: number;
}

type AppMode = "route" | "fleet";

export default function SolisDashboard() {
  const [mode, setMode] = useState<AppMode>("route");

  // ─── Single Route State ───
  const [startLat, setStartLat] = useState("33.3152");
  const [startLon, setStartLon] = useState("44.3661");
  const [endLat, setEndLat] = useState("33.3000");
  const [endLon, setEndLon] = useState("44.3800");
  const [timeOfDay, setTimeOfDay] = useState("2025-07-15T14:00");
  const [maxDetour, setMaxDetour] = useState(15);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RouteResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // ─── Fleet Mode State ───
  const [fleetStops, setFleetStops] = useState<{ lat: string; lon: string; label: string }[]>([
    { lat: "33.31", lon: "44.37", label: "Stop A" },
    { lat: "33.30", lon: "44.38", label: "Stop B" },
    { lat: "33.32", lon: "44.39", label: "Stop C" },
  ]);
  const [fleetResult, setFleetResult] = useState<FleetResult | null>(null);

  // ─── Departure Prediction State ───
  const [departureResult, setDepartureResult] = useState<DepartureResult | null>(null);
  const [departureLoading, setDepartureLoading] = useState(false);

  const center = useMemo(
    () => ({
      lat: (parseFloat(startLat) + parseFloat(endLat)) / 2,
      lng: (parseFloat(startLon) + parseFloat(endLon)) / 2,
    }),
    [startLat, startLon, endLat, endLon]
  );

  // ─── Single Route Handler ───
  const handleOptimize = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    setDepartureResult(null);

    try {
      const res = await fetch("http://localhost:8000/api/v1/route", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_lat: parseFloat(startLat),
          start_lon: parseFloat(startLon),
          end_lat: parseFloat(endLat),
          end_lon: parseFloat(endLon),
          time_of_day: timeOfDay + ":00+03:00",
          max_detour_percent: maxDetour,
          k_paths: 10,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Request failed");
      }

      const data: RouteResult = await res.json();
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  // ─── Fleet Route Handler ───
  const handleFleetOptimize = async () => {
    setLoading(true);
    setError(null);
    setFleetResult(null);

    try {
      const res = await fetch("http://localhost:8000/api/v1/fleet-route", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          depot: { lat: parseFloat(startLat), lon: parseFloat(startLon), label: "Depot" },
          stops: fleetStops.map(s => ({
            lat: parseFloat(s.lat),
            lon: parseFloat(s.lon),
            label: s.label,
          })),
          time_of_day: timeOfDay + ":00+03:00",
          max_detour_percent: maxDetour,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Fleet routing failed");
      }

      const data: FleetResult = await res.json();
      setFleetResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  // ─── Departure Prediction Handler ───
  const handlePredictDeparture = async () => {
    setDepartureLoading(true);
    try {
      const datePart = timeOfDay.split("T")[0];
      const res = await fetch("http://localhost:8000/api/v1/predict-departure", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_lat: parseFloat(startLat),
          start_lon: parseFloat(startLon),
          end_lat: parseFloat(endLat),
          end_lon: parseFloat(endLon),
          date: datePart,
          interval_minutes: 60,
          start_hour: 6,
          end_hour: 18,
        }),
      });
      if (!res.ok) throw new Error("Prediction failed");
      const data: DepartureResult = await res.json();
      setDepartureResult(data);
    } catch (e) {
      console.error(e);
    } finally {
      setDepartureLoading(false);
    }
  };

  // ─── Google Maps Navigation Link ───
  const getGoogleMapsLink = () => {
    if (!result) return "#";
    const origin = `${startLat},${startLon}`;
    const destination = `${endLat},${endLon}`;
    // Use the shadiest route waypoints (every 5th coord for manageable waypoint count)
    const coords = result.shadiest_route.coords;
    const step = Math.max(1, Math.floor(coords.length / 8));
    const waypoints = coords
      .filter((_: [number, number], i: number) => i % step === 0 && i > 0 && i < coords.length - 1)
      .map((c: [number, number]) => `${c[0]},${c[1]}`)
      .join("|");
    return `https://www.google.com/maps/dir/?api=1&origin=${origin}&destination=${destination}&waypoints=${waypoints}&travelmode=driving`;
  };

  // ─── Fleet Stop Management ───
  const addFleetStop = () => {
    setFleetStops([...fleetStops, { lat: "33.30", lon: "44.38", label: `Stop ${String.fromCharCode(65 + fleetStops.length)}` }]);
  };

  const removeFleetStop = (index: number) => {
    setFleetStops(fleetStops.filter((_, i) => i !== index));
  };

  const updateFleetStop = (index: number, field: "lat" | "lon" | "label", value: string) => {
    const updated = [...fleetStops];
    updated[index] = { ...updated[index], [field]: value };
    setFleetStops(updated);
  };

  return (
    <div className="solis-app-v2">
      {/* ─── Full Bleed Map Background ─── */}
      <div className="map-background">
        <MapView
          center={center}
          startLat={parseFloat(startLat)}
          startLon={parseFloat(startLon)}
          endLat={parseFloat(endLat)}
          endLon={parseFloat(endLon)}
          result={result}
          fleetResult={fleetResult}
          onMarkerDragEnd={(type: 'start' | 'end', lat: number, lon: number) => {
            if (type === 'start') {
              setStartLat(lat.toString());
              setStartLon(lon.toString());
            } else {
              setEndLat(lat.toString());
              setEndLon(lon.toString());
            }
          }}
        />
      </div>

      {/* ─── Floating Search Control Panel ─── */}
      <div className="floating-panel control-panel">
        <div className="panel-header">
          <h1>Project Solis</h1>
          <p>Heat-Aware Route Optimizer V3</p>
        </div>

        {/* Mode Toggle */}
        <div className="mode-toggle">
          <button
            className={`mode-btn ${mode === "route" ? "active" : ""}`}
            onClick={() => { setMode("route"); setFleetResult(null); }}
          >
            Single Route
          </button>
          <button
            className={`mode-btn ${mode === "fleet" ? "active" : ""}`}
            onClick={() => { setMode("fleet"); setResult(null); }}
          >
            Fleet Mode
          </button>
        </div>

        <div className="panel-body">
          {mode === "route" ? (
            <>
              <GeocodeInput
                label="Start Point"
                placeholder="Type a location..."
                initialValue="Baghdad"
                onLocationSelect={(lat, lon) => {
                  setStartLat(lat.toString());
                  setStartLon(lon.toString());
                }}
              />
              <GeocodeInput
                label="Destination"
                placeholder="Type a destination..."
                onLocationSelect={(lat, lon) => {
                  setEndLat(lat.toString());
                  setEndLon(lon.toString());
                }}
              />
            </>
          ) : (
            <>
              <GeocodeInput
                label="Depot (Starting Point)"
                placeholder="Depot location..."
                initialValue="Baghdad"
                onLocationSelect={(lat, lon) => {
                  setStartLat(lat.toString());
                  setStartLon(lon.toString());
                }}
              />
              <div className="fleet-stops-header">
                <span className="input-label">Delivery Stops</span>
                <button className="add-stop-btn" onClick={addFleetStop}>+ Add Stop</button>
              </div>
              <div className="fleet-stops-list">
                {fleetStops.map((stop, i) => (
                  <div key={i} className="fleet-stop-item">
                    <input
                      className="fleet-stop-label"
                      value={stop.label}
                      onChange={(e) => updateFleetStop(i, "label", e.target.value)}
                    />
                    <input
                      className="fleet-stop-coord"
                      placeholder="Lat"
                      value={stop.lat}
                      onChange={(e) => updateFleetStop(i, "lat", e.target.value)}
                    />
                    <input
                      className="fleet-stop-coord"
                      placeholder="Lon"
                      value={stop.lon}
                      onChange={(e) => updateFleetStop(i, "lon", e.target.value)}
                    />
                    <button className="remove-stop-btn" onClick={() => removeFleetStop(i)}>×</button>
                  </div>
                ))}
              </div>
            </>
          )}

          <div className="input-group mt-4">
            <label className="input-label">Time of Day</label>
            <input
              type="datetime-local"
              className="solis-input"
              value={timeOfDay}
              onChange={(e) => setTimeOfDay(e.target.value)}
            />
          </div>

          <div className="input-group mt-4">
            <div className="slider-header">
              <span className="input-label">Detour Tolerance</span>
              <span className="slider-value">+{maxDetour}%</span>
            </div>
            <input
              type="range"
              className="solis-slider"
              min={5}
              max={30}
              step={1}
              value={maxDetour}
              onChange={(e) => setMaxDetour(parseInt(e.target.value))}
            />
          </div>

          {error && <div className="error-card">{error}</div>}

          <button
            className={`solis-btn-primary ${loading ? "loading" : ""}`}
            onClick={mode === "route" ? handleOptimize : handleFleetOptimize}
            disabled={loading}
          >
            {loading
              ? "Optimizing routes..."
              : mode === "route"
              ? "Find Shadiest Route"
              : `Optimize ${fleetStops.length} Stops`}
          </button>

          {/* Predict Best Departure — shown in single route mode */}
          {mode === "route" && (
            <button
              className={`solis-btn-secondary ${departureLoading ? "loading" : ""}`}
              onClick={handlePredictDeparture}
              disabled={departureLoading}
            >
              {departureLoading ? "Simulating..." : "Predict Best Departure Time"}
            </button>
          )}
        </div>
      </div>

      {/* ─── Floating Result Panel (Single Route) ─── */}
      {result && mode === "route" && (
        <div className="floating-panel result-panel">
          <div className="result-header">
            <h3>Route Analysis</h3>
            <div className="sun-badge">
              Sun Alt: {result.sun_position.altitude.toFixed(1)}°
            </div>
          </div>

          <div className="comparison-grid">
            <div className="route-option">
              <div className="option-head">
                <h4>Fastest</h4>
                <span className="badge baseline">Baseline</span>
              </div>
              <div className="option-stats">
                <div className="stat">
                  <span className="val">{result.fastest_route.distance_km}</span>
                  <span className="lbl">km</span>
                </div>
                <div className="stat highlight-bad">
                  <span className="val">{(result.fastest_route.shade_score * 100).toFixed(0)}%</span>
                  <span className="lbl">Shaded</span>
                </div>
              </div>
            </div>

            <div className="route-option">
              <div className="option-head">
                <h4>Balanced</h4>
                <span className="badge detour">
                  {result.balanced_route.distance_km > result.fastest_route.distance_km
                    ? `+${((result.balanced_route.distance_km / result.fastest_route.distance_km - 1) * 100).toFixed(1)}%`
                    : "Same"}
                </span>
              </div>
              <div className="option-stats">
                <div className="stat">
                  <span className="val">{result.balanced_route.distance_km}</span>
                  <span className="lbl">km</span>
                </div>
                <div className="stat highlight-good">
                  <span className="val">{(result.balanced_route.shade_score * 100).toFixed(0)}%</span>
                  <span className="lbl">Shaded</span>
                </div>
              </div>
            </div>

            <div className="route-option winner">
              <div className="option-head">
                <h4>Shadiest</h4>
                <span className="badge detour">+{result.detour_percent}%</span>
              </div>
              <div className="option-stats">
                <div className="stat">
                  <span className="val">{result.shadiest_route.distance_km}</span>
                  <span className="lbl">km</span>
                </div>
                <div className="stat highlight-good">
                  <span className="val">{(result.shadiest_route.shade_score * 100).toFixed(0)}%</span>
                  <span className="lbl">Shaded</span>
                </div>
              </div>
            </div>
          </div>

          {/* Navigation Export Button */}
          <a
            href={getGoogleMapsLink()}
            target="_blank"
            rel="noopener noreferrer"
            className="solis-btn-nav"
          >
            Navigate in Google Maps
          </a>

          <div className="insight-footer">
            Evaluated {result.candidates_evaluated} distinct paths
          </div>
        </div>
      )}

      {/* ─── Fleet Result Panel ─── */}
      {fleetResult && mode === "fleet" && (
        <div className="floating-panel result-panel fleet-result">
          <div className="result-header">
            <h3>Fleet Optimization</h3>
            <div className="sun-badge">
              {fleetResult.total_stops} stops
            </div>
          </div>

          <div className="fleet-summary">
            <div className="fleet-stat">
              <span className="fleet-val">{fleetResult.total_distance_km}</span>
              <span className="fleet-lbl">Total KM</span>
            </div>
            <div className="fleet-stat">
              <span className="fleet-val">{(fleetResult.average_shade_score * 100).toFixed(0)}%</span>
              <span className="fleet-lbl">Avg Shade</span>
            </div>
          </div>

          <div className="fleet-sequence">
            <span className="input-label">Optimized Sequence</span>
            <div className="sequence-chain">
              {fleetResult.optimized_sequence.map((name, i) => (
                <span key={i} className="sequence-node">
                  {i > 0 && <span className="sequence-arrow">→</span>}
                  {name}
                </span>
              ))}
            </div>
          </div>

          <div className="fleet-legs">
            {fleetResult.legs.map((leg, i) => (
              <div key={i} className="fleet-leg-item">
                <div className="leg-route">
                  <span className="leg-from">{leg.from.label}</span>
                  <span className="leg-arrow">→</span>
                  <span className="leg-to">{leg.to.label}</span>
                </div>
                <div className="leg-stats">
                  <span>{leg.distance_km} km</span>
                  <span className={leg.shade_score > 0.5 ? "shade-good" : "shade-bad"}>
                    {(leg.shade_score * 100).toFixed(0)}% shaded
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ─── Departure Prediction Panel ─── */}
      {departureResult && (
        <div className="floating-panel departure-panel">
          <div className="result-header">
            <h3>Best Departure Time</h3>
          </div>

          <div className="departure-recommendation">
            <div className="departure-best">
              <span className="departure-time">{departureResult.recommended_departure.time}</span>
              <span className="departure-label">Best Time</span>
              <span className="departure-shade">
                {(departureResult.recommended_departure.shade_score * 100).toFixed(0)}% shade
              </span>
            </div>
            <div className="departure-improvement">
              +{departureResult.shade_improvement_pct}% more shade vs worst time
            </div>
          </div>

          <div className="departure-timeline">
            <span className="input-label">Shade Timeline</span>
            <div className="timeline-bars">
              {departureResult.timeline.map((slot, i) => (
                <div key={i} className="timeline-bar-wrapper">
                  <div
                    className={`timeline-bar ${
                      slot.time === departureResult.recommended_departure.time ? "bar-best" : ""
                    }`}
                    style={{ height: `${Math.max(4, slot.shade_score * 80)}px` }}
                    title={`${slot.time}: ${(slot.shade_score * 100).toFixed(0)}% shade`}
                  />
                  <span className="timeline-label">{slot.time}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
