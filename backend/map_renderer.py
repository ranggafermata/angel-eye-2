# map_renderer.py
import folium
from backend import tle_tracker
import streamlit as st

# Define tile attributions
TILES = {
    "OpenStreetMap": {
        "url": "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attr": '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }
}

def create_map(observer_location, ground_stations=[], visible_satellites=[], tle_satellites=[]):
    lat, lon = observer_location
    tile_config = TILES["OpenStreetMap"]
    

   # Create a new map each time
    fmap = folium.Map(
        location=[lat, lon], 
        zoom_start=3,
        tiles=tile_config["url"],
        attr=tile_config["attr"],
        control_scale=True
    )

    # Observer marker
    folium.Marker(
        location=[lat, lon],
        popup="Observer Location",
        tooltip="Your Position",
        icon=folium.Icon(color="green", icon="user", prefix="fa")
    ).add_to(fmap)

    # Ground stations
    for station in ground_stations:
        try:
            if not isinstance(station["lat"], (int, float)) or not isinstance(station["lon"], (int, float)):
                continue
                
            folium.Marker(
                location=[station["lat"], station["lon"]],
                popup=(
                    f"<b>{station['name']}</b><br>"
                    f"Status: {station['status']}<br>"
                    f"Elevation: {station.get('elevation', 'N/A')}m"
                ),
                tooltip=station['name'],
                icon=folium.Icon(color="blue", icon="wifi", prefix="fa")
            ).add_to(fmap)
        except Exception as e:
            print(f"Error adding ground station: {e}")

    # Visible satellites - using ACTUAL positions
    # Visible satellites
    for sat in visible_satellites:
        try:
            if sat.get('altitude_deg', 0) > 5:
                if "latitude_deg" not in sat or "longitude_deg" not in sat:
                    continue
                    
                folium.Marker(
                    location=[sat['latitude_deg'], sat['longitude_deg']],
                    popup=(
                        f"<b>{sat['name']}</b><br>"
                        f"Alt: {sat['altitude_deg']}°<br>"
                        f"Az: {sat['azimuth_deg']}°<br>"
                        f"Dist: {sat['distance_km']}km"
                    ),
                    tooltip=sat['name'],
                    icon=folium.Icon(color="red", icon="satellite", prefix="fa")
                ).add_to(fmap)
        except Exception as e:
            print(f"Error adding satellite marker: {e}")

    # Orbital paths
    for i, tle_sat in enumerate(tle_satellites[:3]):
        try:
            name, line1, line2 = tle_sat
            ground_track = tle_tracker.get_satellite_ground_track([line1, line2])
            
            if ground_track and len(ground_track) > 1:
                folium.PolyLine(
                    locations=ground_track,
                    color="orange", 
                    weight=1.5, 
                    popup=f"{name} Orbit",
                    tooltip=f"{name} Ground Track"
                ).add_to(fmap)
        except Exception as e:
            print(f"Error drawing orbit: {e}")

    # Add legend
    add_map_legend(fmap)
    
    return fmap

def add_map_legend(fmap):
    """Add map legend"""
    legend_html = '''
    <div style="position: fixed; 
                bottom: 50px; left: 50px; width: 150px; height: 120px; 
                border:2px solid grey; z-index:9999; font-size:14px;
                background-color:white;
                padding:10px;">
        <b>Map Legend</b><br>
        <div style="display: flex; align-items: center;">
            <div style="background: green; width: 15px; height: 15px; border-radius: 50%;"></div>
            <span style="margin-left: 5px;">Observer</span>
        </div>
        <div style="display: flex; align-items: center;">
            <div style="background: blue; width: 15px; height: 15px; border-radius: 50%;"></div>
            <span style="margin-left: 5px;">Ground Station</span>
        </div>
        <div style="display: flex; align-items: center;">
            <div style="background: red; width: 15px; height: 15px; border-radius: 50%;"></div>
            <span style="margin-left: 5px;">Satellite</span>
        </div>
        <div style="display: flex; align-items: center;">
            <div style="border-top: 2px solid orange; width: 15px;"></div>
            <span style="margin-left: 5px;">Orbit Path</span>
        </div>
    </div>
    '''
    fmap.get_root().html.add_child(folium.Element(legend_html))
