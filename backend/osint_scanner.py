import requests
import os
import json
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

SATNOGS_API_BASE = "https://db.satnogs.org/api"
NETWORK_API_BASE = "https://network.satnogs.org/api"

def create_session():
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    return session

def fetch_stations():
    session = create_session()
    url = f"{NETWORK_API_BASE}/stations/"
    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()
        stations = response.json()
        safe_stations = []
        
        for s in stations:
            # Handle missing fields safely
            if 'id' not in s or 'name' not in s or 'lat' not in s or 'lon' not in s or 'status' not in s:
                continue
                
            if s['status'] != 'Online':
                continue
                
            try:
                # Ensure coordinates are numbers
                lat_val = float(s['lat'])
                lon_val = float(s['lon'])
            except (TypeError, ValueError):
                continue
                
            safe_stations.append({
                'id': s['id'],
                'name': s['name'],
                'lat': lat_val,
                'lon': lon_val,
                'elevation': s.get('elevation'),
                'status': s['status'],
                'ground_station': s.get('antenna')
            })
        return safe_stations
    except Exception as e:
        print(f"Error fetching stations: {e}")
        return []

def fetch_transmitters(limit=50):
    session = create_session()
    url = f"{SATNOGS_API_BASE}/transmitters/?limit={limit}"
    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()
        transmitters = response.json()
        results = []
        
        for t in transmitters:
            # Safely handle missing fields
            results.append({
                'uuid': t.get('uuid', 'N/A'),
                'description': t.get('description', ''),
                'mode': t.get('mode', ''),
                'baud': t.get('baud'),
                'frequency': t.get('frequency'),
                'satellite': t['satellite']['name'] if t.get('satellite') else None
            })
        return results
    except Exception as e:
        print(f"Error fetching transmitters: {e}")
        return []

def main():
    print("[*] Fetching SatNOGS ground stations...")
    stations = fetch_stations()
    print(f"[+] {len(stations)} online ground stations found.")

    print("[*] Fetching known transmitters...")
    transmitters = fetch_transmitters()
    print(f"[+] {len(transmitters)} transmitters found.")

    result = {
        'stations': stations,
        'transmitters': transmitters
    }

    os.makedirs('data', exist_ok=True)
    with open('data/satnogs_results.json', 'w') as f:
        json.dump(result, f, indent=2)

    print("[✔] Data saved to data/satnogs_results.json")

if __name__ == "__main__":
    main()
