"use client";

import React, { useEffect } from "react";
import { MapContainer, TileLayer, Marker, Popup, Polyline, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

// Fix Leaflet default marker icons in Next.js
const startIcon = new L.Icon({
  iconUrl: "https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-green.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

const endIcon = new L.Icon({
  iconUrl: "https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-red.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

const stopIcon = new L.Icon({
  iconUrl: "https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-blue.png",
  shadowUrl: "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png",
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41],
});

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

export interface MapViewProps {
  center: { lat: number; lng: number };
  startLat: number;
  startLon: number;
  endLat: number;
  endLon: number;
  result: RouteResult | null;
  fleetResult?: FleetResult | null;
  onMarkerDragEnd?: (type: 'start' | 'end', lat: number, lon: number) => void;
}

// Component to fit bounds when result changes
function FitBounds({ startLat, startLon, endLat, endLon, result, fleetResult }: {
  startLat: number; startLon: number; endLat: number; endLon: number;
  result: RouteResult | null;
  fleetResult?: FleetResult | null;
}) {
  const map = useMap();

  useEffect(() => {
    if (result || fleetResult) {
      const bounds = L.latLngBounds(
        [Math.min(startLat, endLat) - 0.005, Math.min(startLon, endLon) - 0.005],
        [Math.max(startLat, endLat) + 0.005, Math.max(startLon, endLon) + 0.005]
      );

      // Extend bounds for fleet stops
      if (fleetResult) {
        fleetResult.legs.forEach(leg => {
          bounds.extend([leg.from.lat, leg.from.lon]);
          bounds.extend([leg.to.lat, leg.to.lon]);
        });
      }

      map.fitBounds(bounds, { padding: [50, 50] });
    }
  }, [result, fleetResult, startLat, startLon, endLat, endLon, map]);

  return null;
}

const LEG_COLORS = ["#1e293b", "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899"];

export default function MapView({ center, startLat, startLon, endLat, endLon, result, fleetResult, onMarkerDragEnd }: MapViewProps) {
  const fastestRoute = result?.fastest_route?.coords || null;
  const balancedRoute = result?.balanced_route?.coords || null;
  const shadiestRoute = result?.shadiest_route?.coords || null;

  return (
    <MapContainer
      center={[center.lat, center.lng]}
      zoom={14}
      style={{ width: "100%", height: "100%" }}
      zoomControl={false}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />

      {/* Start Marker */}
      <Marker
        position={[startLat, startLon]}
        icon={startIcon}
        draggable={true}
        eventHandlers={{
          dragend: (e) => {
            const marker = e.target;
            const pos = marker.getLatLng();
            if (onMarkerDragEnd) onMarkerDragEnd('start', pos.lat, pos.lng);
          }
        }}
      >
        <Popup>
          <b>Start / Depot</b>
          <br />
          {startLat.toFixed(4)}, {startLon.toFixed(4)}
        </Popup>
      </Marker>

      {/* End Marker (only in single route mode) */}
      {!fleetResult && (
        <Marker
          position={[endLat, endLon]}
          icon={endIcon}
          draggable={true}
          eventHandlers={{
            dragend: (e) => {
              const marker = e.target;
              const pos = marker.getLatLng();
              if (onMarkerDragEnd) onMarkerDragEnd('end', pos.lat, pos.lng);
            }
          }}
        >
          <Popup>
            <b>Destination</b>
            <br />
            {endLat.toFixed(4)}, {endLon.toFixed(4)}
          </Popup>
        </Marker>
      )}

      {/* ─── Single Route Lines ─── */}
      {fastestRoute && (
        <Polyline
          positions={fastestRoute}
          pathOptions={{
            color: "#ef4444",
            weight: 3,
            opacity: 0.5,
            dashArray: "6, 6",
          }}
        />
      )}

      {balancedRoute && (
        <Polyline
          positions={balancedRoute}
          pathOptions={{
            color: "#3b82f6",
            weight: 5,
            opacity: 0.7,
          }}
        />
      )}

      {shadiestRoute && (
        <Polyline
          positions={shadiestRoute}
          pathOptions={{
            color: "#1e293b",
            weight: 6,
            opacity: 0.9,
          }}
        />
      )}

      {/* ─── Fleet Mode: Stop Markers + Leg Lines ─── */}
      {fleetResult && fleetResult.legs.map((leg, i) => (
        <React.Fragment key={i}>
          {/* Stop markers */}
          <Marker position={[leg.to.lat, leg.to.lon]} icon={stopIcon}>
            <Popup>
              <b>{leg.to.label}</b>
              <br />
              Stop #{i + 1}
            </Popup>
          </Marker>

          {/* Leg polyline */}
          {leg.coords && leg.coords.length > 0 && (
            <Polyline
              positions={leg.coords}
              pathOptions={{
                color: LEG_COLORS[i % LEG_COLORS.length],
                weight: 5,
                opacity: 0.8,
              }}
            />
          )}
        </React.Fragment>
      ))}

      <FitBounds
        startLat={startLat}
        startLon={startLon}
        endLat={endLat}
        endLon={endLon}
        result={result}
        fleetResult={fleetResult}
      />
    </MapContainer>
  );
}
