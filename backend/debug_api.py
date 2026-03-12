"""Quick test script to debug the 500 error."""
import requests
import json
import traceback

url = "http://localhost:8000/api/v1/route"
payload = {
    "start_lat": 33.3152,
    "start_lon": 44.3661,
    "end_lat": 33.3000,
    "end_lon": 44.3800,
    "time_of_day": "2025-07-15T14:00:00+03:00",
    "max_detour_percent": 15,
    "k_paths": 10,
}

try:
    resp = requests.post(url, json=payload, timeout=120)
    print(f"Status: {resp.status_code}")
    print(f"Response: {json.dumps(resp.json(), indent=2)}")
except Exception as e:
    print(f"Error: {e}")
    traceback.print_exc()
