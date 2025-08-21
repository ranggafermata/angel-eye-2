# tle_tracker.py 
from skyfield.api import Topos, Loader, EarthSatellite
load = Loader('~/skyfield-data')
from datetime import timedelta, datetime
import requests
from functools import lru_cache
import json
from dotenv import load_dotenv
load_dotenv()

import os

#SPACE_TRACK_USER = os.getenv("SPACE_TRACK_USER")
#SPACE_TRACK_PASS = os.getenv("SPACE_TRACK_PASS")

#SPACE_TRACK_LOGIN = "https://www.space-track.org/ajaxauth/login"
#SPACE_TRACK_TLE_URL = "https://www.space-track.org/basicspacedata/query/class/gp/decay_date/null-val/epoch/%3Enow-30/orderby/norad_cat_id/format/json"
   
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle"

#def fetch_tle_spacetrack():
    #session = requests.Session()
    #login_payload = {
        #"identity": SPACE_TRACK_USER,
        #"password": SPACE_TRACK_PASS
    #}

    #try:
        # Login
        #login_resp = session.post(SPACE_TRACK_LOGIN, data=login_payload)
        #login_resp.raise_for_status()

        # Get TLE data
        #tle_resp = session.get(SPACE_TRACK_TLE_URL)
        #tle_resp.raise_for_status()
        #tle_data = tle_resp.text.strip().splitlines()

        #satellites = []
        #for i in range(0, len(tle_data), 3):
            #if i + 2 < len(tle_data):
                #name = tle_data[i].strip()
                #line1 = tle_data[i + 1].strip()
                # = tle_data[i + 2].strip()
                #satellites.append((name, line1, line2))

        #return satellites

    #except Exception as e:
        #print(f"Space-Track error: {e}")
        #return []

@lru_cache(maxsize=1)  # Remove TTL parameter
def fetch_tle():
    try:
        response = requests.get(TLE_URL, timeout=15)
        response.raise_for_status()
        tle_lines = response.text.strip().split('\n')
        satellites = []
        
        for i in range(0, len(tle_lines), 3):
            if i + 2 < len(tle_lines):
                name = tle_lines[i].strip()
                line1 = tle_lines[i+1].strip()
                line2 = tle_lines[i+2].strip()
                
                # Skip invalid TLEs
                if len(line1) < 50 or len(line2) < 50:
                    continue
                    
                satellites.append((name, line1, line2))
        
        return satellites
    except Exception as e:
        print(f"Error fetching TLE data: {e}")
        return []
    #return fetch_tle_spacetrack()


def compute_positions(satellites, observer_location):
    ts = load.timescale()
    t = ts.now()
    results = []
    
    for name, line1, line2 in satellites:
        try:
            sat = EarthSatellite(line1, line2, name, ts)
            difference = sat - observer_location
            topocentric = difference.at(t)
            alt, az, distance = topocentric.altaz()
            
            # Get actual subpoint
            geocentric = sat.at(t)
            subpoint = geocentric.subpoint()
            
            # Only include visible satellites
            if alt.degrees > -5:  # Above horizon
                results.append({
                    'name': name,
                    'altitude_deg': round(alt.degrees, 2),
                    'azimuth_deg': round(az.degrees, 2),
                    'distance_km': round(distance.km, 2),
                    'latitude_deg': round(subpoint.latitude.degrees, 2),
                    'longitude_deg': round(subpoint.longitude.degrees, 2)
                })
        except Exception as e:
            print(f"Error processing {name}: {e}")
            continue
            
    return results

if __name__ == "__main__":
    satellites = fetch_tle()
    observer = Topos(latitude_degrees=-6.9, longitude_degrees=107.6)  # Example: Bandung
    visible_satellites = compute_positions(satellites, observer)

    for sat in visible_satellites[:10]:
        print(sat)

def save_visible_satellites(lat, lon, output_path="frontend/public_map/data/tle_visible.json"):
    observer = get_observer(lat, lon)
    satellites = fetch_tle()
    visible = compute_positions(satellites, observer)
    
    os.makedirs("data", exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(visible, f, indent=2)
    
    print(f"[✔] Saved {len(visible)} visible satellites to {output_path}")

def save_orbit_tracks(sample_count=3, output_path="frontend/public_map/data/tle_orbits.json"):
    satellites = fetch_tle()
    tracks = []

    for i, (name, line1, line2) in enumerate(satellites[:sample_count]):
        try:
            track = get_satellite_ground_track([line1, line2])
            tracks.append({
                "name": name,
                "track": track
            })
        except Exception as e:
            print(f"Error generating orbit for {name}: {e}")
            continue

    os.makedirs("data", exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(tracks, f, indent=2)

    print(f"[✔] Saved orbit tracks for {len(tracks)} satellites to {output_path}")

def get_observer(lat, lon):
    return Topos(latitude_degrees=lat, longitude_degrees=lon)


def get_satellite_ground_track(tle_lines, duration_minutes=90, step_seconds=30):
    ts = load.timescale()
    t0 = ts.now()
    
    satellite = EarthSatellite(tle_lines[0], tle_lines[1])
    subpoints = []
    
    # Calculate points
    for i in range(int(duration_minutes * 60 / step_seconds)):
        t = ts.utc(t0.utc_datetime() + timedelta(seconds=i * step_seconds))
        geocentric = satellite.at(t)
        subpoint = geocentric.subpoint()
        subpoints.append([subpoint.latitude.degrees, subpoint.longitude.degrees])
            
    return subpoints

def save_live_positions(output_path="frontend/public_map/data/tle_live.json", count=10):
    ts = load.timescale()
    now = ts.now()
    sats = fetch_tle()
    live = []

    for name, l1, l2 in sats[:count]:
        try:
            sat = EarthSatellite(l1, l2, name, ts)
            geo = sat.at(now).subpoint()
            live.append({
                "name": name,
                "latitude": geo.latitude.degrees,
                "longitude": geo.longitude.degrees,
                "altitude_km": geo.elevation.km
            })
        except Exception as e:
            continue

    os.makedirs("data", exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(live, f, indent=2)

    print(f"[✔] Saved live TLE positions to {output_path}")


def refresh_tle_data(lat=-6.9, lon=107.6):
    print("[*] Refreshing visible satellites and orbital tracks from Space-Track...")
    save_visible_satellites(lat, lon)
    save_orbit_tracks()
    print("[✔] TLE data refreshed.")