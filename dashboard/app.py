import streamlit as st
import json
import os
import sys
import time
from pathlib import Path
import traceback
from otb_processor import process_ndvi
from backend import auto_ndvi

sys.path.append(str(Path(__file__).resolve().parent.parent))
from backend import tle_tracker, osint_scanner, map_renderer
from streamlit_folium import st_folium


st.set_page_config(page_title="SATCOM Security Analyzer", layout="wide")

# Initialize session state
if 'visible_satellites' not in st.session_state:
    st.session_state.visible_satellites = []
if 'satellites' not in st.session_state:
    st.session_state.satellites = tle_tracker.fetch_tle()
if 'map_key_version' not in st.session_state:
    st.session_state.map_key_version = 0


st.title("🛰️ Satellite Communication Security Analyzer")
st.markdown("Get a real-time view of SATCOM activity via SatNOGS + TLE Tracking")

st.set_page_config(page_title="AE 2: Orbital Edition", layout="wide")
st.title("🛰 Angel's Eye 2: Orbital Edition")
st.write("High-Performance Satellite Communication & Sensing Analysis")

# --- Load or fetch SatNOGS data ---
data_dir = Path("../data")
data_dir.mkdir(exist_ok=True)
satnogs_file = data_dir / "satnogs_results.json"

# --- Sidebar ---
st.sidebar.header("📡 Observer Location")

# Use a unique key for each widget based on its position in the UI
lat = st.sidebar.number_input("Latitude", value=-6.9, key="sidebar_lat")
lon = st.sidebar.number_input("Longitude", value=107.6, key="sidebar_lon")
observer_location = (lat, lon)

st.sidebar.header("🔧 Configuration")
min_altitude = st.sidebar.slider("Minimum Altitude (degrees)", 0, 90, 10, key="sidebar_min_alt")
auto_refresh = st.sidebar.checkbox("Auto-refresh (every 60s)", False, key="sidebar_auto_refresh")

# Data refresh buttons
st.sidebar.header("🔄 Data Refresh")
if st.sidebar.button("🔄 Refresh SatNOGS Data", key="refresh_satnogs_btn"):
    with st.spinner("Fetching SatNOGS data..."):
        try:
            osint_scanner.main()
            st.success("SatNOGS data refreshed successfully!")
            st.session_state.map_key_version += 1
        except Exception as e:
            st.error(f"Error refreshing SatNOGS data: {e}")

if st.sidebar.button("🛰️ Track Visible Satellites", key="track_sats_btn"):
    with st.spinner("Calculating satellite positions..."):
        observer = tle_tracker.get_observer(lat, lon)
        st.session_state.visible_satellites = tle_tracker.compute_positions(
            st.session_state.satellites, 
            observer
        )
        st.session_state.map_key_version += 1
    
if st.sidebar.button("🔁 Refresh Space-Track TLEs", key="refresh_tle_btn"):
    with st.spinner("Fetching TLEs from Space-Track..."):
        try:
            tle_tracker.refresh_tle_data(lat, lon)
            st.session_state.map_key_version += 1
            st.success("TLE data refreshed successfully!")
        except Exception as e:
            st.error(f"Error refreshing TLE data: {e}")
st.sidebar.header("🛰️ NDVI (Live)")
ndvi_radius_km = st.sidebar.number_input("NDVI half-width (km)", value=5, min_value=1, max_value=200)
if st.sidebar.button("🔁 Generate NDVI (around observer)"):
    lon, lat = observer_location  # note observer_location currently (lat, lon) in your app - check ordering
    # auto_ndvi.run_ndvi_for_bbox expects center=(lon, lat)
    result = auto_ndvi.run_ndvi_for_bbox(center=(lon, lat), half_width_km=ndvi_radius_km)
    if result.get("ok"):
        st.success("NDVI generated successfully.")
        st.session_state.map_key_version += 1  # cause map refresh if needed
    else:
        st.error(f"NDVI failed: {result.get('error')}")
        
# Load SatNOGS data
if satnogs_file.exists():
    with open(satnogs_file) as f:
        satnogs_data = json.load(f)
else:
    satnogs_data = {"stations": [], "transmitters": []}

# Filter visible satellites by altitude
filtered_visible = [s for s in st.session_state.visible_satellites 
                    if s.get('altitude_deg', 0) >= min_altitude]

    
# --- Main Map Display ---
st.subheader("🗺️ SATCOM Map View")
try:
    satmap = map_renderer.create_map(
        observer_location,
        ground_stations=satnogs_data['stations'],
        visible_satellites=filtered_visible,
        tle_satellites=st.session_state.satellites[:3]
    )
    
    # Use versioned key for stable map reference
    st_folium(satmap, width=1000, key=f"satcom_map_{st.session_state.map_key_version}")
except Exception as e:
    st.error(f"Map render error: {e}")
    st.text(traceback.format_exc())

st.subheader("🗺️ OpenLayers Map (High-Performance)")
st.components.v1.iframe(
    src="http://localhost:8080",  # You can also use ngrok/tunnel link if hosted
    height=600,
    width=1000
)
NDVI_CACHE_PATH = os.path.join("frontend", "public_map", "assets", "ndvi_output.png")
# --- NDVI Processing Section ---
st.subheader("🌱 NDVI Analysis (Orfeo ToolBox)")

if st.button("🛰 Process NDVI", key="process_ndvi_btn"):
    with st.spinner("Processing NDVI via Orfeo ToolBox..."):
        try:
            ndvi_path = process_ndvi()
            st.success("NDVI processed successfully!")
            st.image(ndvi_path, caption="NDVI Result", use_container_width=True)
        except Exception as e:
            st.error(f"Error processing NDVI: {e}")

bands_ready = os.path.exists("input/B4.tif") and os.path.exists("input/B8.tif")

# If NDVI already processed before, load it
if os.path.exists(NDVI_CACHE_PATH):
    st.image(NDVI_CACHE_PATH, caption="NDVI Result (Cached)", use_container_width=True)

if st.button("🛰 Process NDVI", key="process_ndvi_btn"):
    with st.spinner("Processing NDVI via Orfeo ToolBox..."):
        try:
            ndvi_path = process_ndvi()
            st.success("✅ NDVI processed successfully!")
            st.image(ndvi_path, caption="NDVI Result", use_container_width=True)
        except Exception as e:
            st.error(str(e))

# --- Data Display ---
col1, col2 = st.columns(2)

with col1:
    st.subheader("🧭 Ground Stations (Online)")
    st.dataframe(satnogs_data['stations'])

with col2:
    st.subheader("📻 Transmitters")
    st.dataframe(satnogs_data['transmitters'])

st.subheader(f"🛰️ Currently Visible Satellites (Above {min_altitude}°)")
if filtered_visible:
    st.dataframe(filtered_visible)
else:
    st.info("No visible satellites meet the altitude criteria")

# Auto-refresh logic
if auto_refresh:
    time.sleep(10)  # Reduced to 10 seconds for demo purposes
    st.session_state.map_key_version += 1
    st.experimental_rerun()

st.markdown("---")
st.caption("AE 2: Orbital Edition — Developed with OpenLayers, Orfeo ToolBox, and Python Streamlit")