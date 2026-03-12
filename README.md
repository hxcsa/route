# Solis Route Optimizer (V3)

Solis is an AI-powered, commercial-grade route optimization engine designed specifically for urban navigation in hot climates. While traditional routing engines optimize solely for distance or time, Solis introduces a crucial third dimension: **Shade Coverage**. 

By intelligently analyzing building heights, road layouts, and dynamic solar geometry, Solis generates routes and delivery sequences that significantly reduce direct sunlight exposure for drivers and delivery personnel.

---

## 🌟 Key Features

### 1. Shade-Aware Routing Engine
- **Three-Tier Options**: Returns the **Fastest** (baseline), **Shadiest** (maximum shade constraint), and **Balanced** (optimal tradeoff) routes.
- **Dynamic Geometric Shadows**: Uses real-time sun positioning algorithms and building footprint/height data to cast accurate metric shadows onto road segments.
- **Route Diversity**: Employs an edge-penalty variation of Yen's K-Shortest Paths to generate physically distinct alternative routes, ensuring the algorithm doesn't just return parallel lanes.

### 2. Multi-Stop Fleet Mode (TSP)
- **Shade-Optimized Sequencing**: Input a depot and up to $\textbf{N}$ delivery stops. Solis solves the Traveling Salesperson Problem (TSP) using a Greedy Nearest-Neighbor heuristic.
- **Per-Leg Analysis**: Each leg of the multi-stop journey is independently scored for shade coverage and distance.

### 3. Predictive Departure AI (Temporal Simulation)
- **Monte Carlo Style Simulation**: Simulates the selected route at 30-minute intervals across the entire day.
- **Smart Recommendations**: Recommends the absolute best time to depart to maximize shade and minimize heat exposure, complete with an interactive shade timeline.

### 4. Premium Navigation Integration
- **Google Maps Ready**: Seamlessly exports any generated route (or multi-stop fleet sequence) directly to the native Google Maps app for turn-by-turn voice navigation via deep linking.

---

## 🏗️ Architecture & Tech Stack

Solis is built with a modern, decoupled architecture focusing on high-performance geospatial processing.

### Backend (Python / FastAPI)
- **Framework**: FastAPI for high-throughput, async API endpoints.
- **Geospatial Engine**:
  - `osmnx` & `networkx`: Road graph generation and shortest-path algorithms.
  - `geopandas` & `shapely`: R-Tree spatial indexing ($O(\log N)$) and polygon intersection math.
- **Solar Math**: `pysolar` for pinpointing the exact azimuth and altitude of the sun based on Lat/Lon and UTC time.
- **Caching**: Local `.cache/` directory to store graph and building geometries, significantly reducing API calls to Overpass/OSM.

### Frontend (Next.js / React)
- **Framework**: Next.js 14+ (App Router).
- **Map Engine**: `react-leaflet` wrapped around Google Maps Tiles for a premium visual experience.
- **Geocoding**: Google Places Autocomplete API (with Nominatim fallback).
- **Styling**: Vanilla CSS with modern glassmorphism, dynamic gradients, and smooth micro-animations.

---

## 🚀 Performance Optimizations (V3 additions)

1. **UTM Coordinate Projection**: To ensure shadow math is 100% accurate, all geographic data (WGS84 Lat/Lon) is projected into a local metric UTM system before processing. 1 meter of shadow accurately covers 1 meter of road.
2. **Spatial Indexing**: Replaced O(N) distance calculations with R-Tree spatial index queries, dropping route scoring time from minutes to milliseconds.
3. **Pre-computation Caches**: The Temporal Simulator pre-filters building adjacencies before running its time-slot loops, eliminating redundant spatial operations.
4. **Dynamic Radius Scaling**: The mapping engine calculates its needed boundary box dynamically based on the straight-line distance between points (up to 25km), preventing "No Path Found" errors on long journeys.
5. **Nighttime Logic State**: Automatically detects when the sun is below the horizon ($Altitude \le 0$) and gracefully defaults to 100% shade routes, bypassing unnecessary geometry math.

---

## 💻 Installation & Local Development

### Prerequisites
- Python 3.9+
- Node.js 18+
- Google Maps API Key (Geocoding & Places)

### 1. Backend Setup
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Or `venv\Scripts\activate` on Windows
pip install -r requirements.txt

# Start the API server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install

# Create a .env.local file
echo "NEXT_PUBLIC_GOOGLE_MAPS_API_KEY=your_api_key_here" > .env.local

# Start the development server
npm run dev
```

The application will be available at `http://localhost:3000`.

---

## 📡 API Reference

### `POST /api/v1/route`
Finds the optimal single route between two points.
- **Payload**: `start_lat`, `start_lon`, `end_lat`, `end_lon`, `time_of_day`, `max_detour_percent`

### `POST /api/v1/fleet-route`
Solves a multi-stop sequence.
- **Payload**: `depot` (lat/lon), `stops` (Array of lat/lon), `time_of_day`

### `POST /api/v1/predict-departure`
Simulates a route across the day.
- **Payload**: `start_lat`, `start_lon`, `end_lat`, `end_lon`, `date`

---

## 🤝 Contributing
Contributions, issues, and feature requests are welcome! Feel free to check the issues page.

---
*Built to redefine urban delivery routing.*
