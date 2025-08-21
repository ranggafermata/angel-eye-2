# backend/auto_ndvi.py
import os
import json
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.session import AWSSession
import boto3
from pystac_client import Client
from datetime import datetime, timedelta
from PIL import Image

# Config - outputs used by your frontend map
ASSETS_DIR = "frontend/public_map/assets"
OUTPUT_PNG = os.path.join(ASSETS_DIR, "ndvi_output.png")
OUTPUT_BOUNDS = os.path.join(ASSETS_DIR, "ndvi_bounds.json")
TEMP_DIR = "temp_bands"

# STAC endpoint
STAC_URL = "https://earth-search.aws.element84.com/v1"

# Utilities
def ensure_dirs():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    os.makedirs(TEMP_DIR, exist_ok=True)

def expand_center_to_bbox(lon, lat, half_width_km=5):
    """
    Convert center lon/lat + half-width in km to a simple bbox in degrees.
    Approximation: 1 deg lat ~ 111 km; lon scaling by cos(lat).
    half_width_km => total box width = 2 * half_width_km
    """
    km_per_deg_lat = 111.0
    km_per_deg_lon = max(1e-6, 111.320 * np.cos(np.deg2rad(lat)))
    half_deg_lat = half_width_km / km_per_deg_lat
    half_deg_lon = half_width_km / km_per_deg_lon
    return [lon - half_deg_lon, lat - half_deg_lat, lon + half_deg_lon, lat + half_deg_lat]

def get_band_asset(scene, prefixes):
    """
    Look for asset key that matches any of prefixes (case-insensitive / substring).
    Returns the asset href (string).
    """
    for pref in prefixes:
        for key, asset in scene.assets.items():
            if pref.lower() == key.lower() or pref.lower() in key.lower():
                href = asset.get("href")
                if href:
                    return href
    raise KeyError(f"No asset found for {prefixes}. Available: {list(scene.assets.keys())}")

def fetch_latest_scene_for_bbox(bbox, days_back=14):
    """
    Query STAC for the latest sentinel-2-l2a-cogs scene overlapping bbox.
    bbox: [minX, minY, maxX, maxY] (lon/lat)
    """
    catalog = Client.open(STAC_URL, ignore_conformance=True)
    start_date = (datetime.utcnow() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00Z")
    end_date = datetime.utcnow().strftime("%Y-%m-%dT00:00:00Z")

    search = catalog.search(
        collections=["sentinel-s2-l2a-cogs"],
        bbox=bbox,
        datetime=f"{start_date}/{end_date}",
        sortby=[{"field": "properties.datetime", "direction": "desc"}],
        limit=1
    )
    items = list(search.get_items())
    if not items:
        return None
    return items[0]

def download_to_file(url, out_path):
    import requests
    r = requests.get(url, stream=True, timeout=60)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        for chunk in r.iter_content(8192):
            if chunk:
                f.write(chunk)

def read_crop_band(href, bbox, target_crs='EPSG:4326'):
    """
    Read band from COG (href). Crop to input bbox (lon/lat).
    Returns numpy array (2D float32) and metadata from the source (profile).
    NOTE: this reads the full band if server doesn't support windowed HTTP range/CRS;
    for most Sentinel COGs on AWS it will stream efficiently.
    """
    session = boto3.Session()
    aws_session = AWSSession(session)
    with rasterio.Env(aws_session):
        with rasterio.open(href) as src:
            # Transform the bbox into the band CRS if needed
            band_crs = src.crs
            # compute window in band CRS from bbox (which is in lon/lat)
            window = rasterio.windows.from_bounds(*bbox, transform=src.transform, width=src.width, height=src.height, boundless=True)
            # read window (clamped)
            data = src.read(1, window=window, boundless=True, fill_value=0).astype(np.float32)
            profile = src.profile
            # if needed, resample to the full original resolution (we keep the read size)
            return data, profile, src.window_transform(window)

def compute_ndvi_from_arrays(red, nir):
    np.seterr(divide='ignore', invalid='ignore')
    # Ensure shapes match (resample outside if needed)
    if red.shape != nir.shape:
        # Simple naive resample of nir to red using numpy (not ideal); better to use rasterio.warp.reproject
        # For simplicity here, if different shapes, we will resize via PIL (nearest)
        nir_img = Image.fromarray(nir.astype(np.float32))
        nir_img = nir_img.resize((red.shape[1], red.shape[0]), Image.BILINEAR)
        nir = np.array(nir_img).astype(np.float32)
    ndvi = (nir - red) / (nir + red + 1e-8)
    ndvi = np.clip(ndvi, -1.0, 1.0)
    return ndvi

def save_ndvi_png_and_bounds(ndvi, bounds, out_png=OUTPUT_PNG, out_bounds=OUTPUT_BOUNDS):
    # Normalize to 0-255 for grayscale then apply palette in frontend or just save grayscale
    ndvi_byte = ((ndvi + 1.0) / 2.0 * 255.0).astype(np.uint8)
    img = Image.fromarray(ndvi_byte)
    img.save(out_png)
    bounds_dict = {"minX": bounds[0], "minY": bounds[1], "maxX": bounds[2], "maxY": bounds[3]}
    with open(out_bounds, "w") as f:
        json.dump(bounds_dict, f)
    return out_png, out_bounds

# Public API
def run_ndvi_for_bbox(bbox=None, center=None, half_width_km=5, days_back=14):
    """
    Run NDVI generation for the provided bbox OR center+half_width_km.
    - bbox: [minLon, minLat, maxLon, maxLat] (preferred)
    - center: (lon, lat) and half_width_km float will expand to bbox.
    Returns dict with status and paths or error message.
    """
    ensure_dirs()

    if bbox is None:
        if center is None:
            return {"ok": False, "error": "Either bbox or center must be provided."}
        lon, lat = center
        bbox = expand_center_to_bbox(lon, lat, half_width_km)

    try:
        scene = fetch_latest_scene_for_bbox(bbox, days_back=days_back)
        if scene is None:
            return {"ok": False, "error": "No sentinel scene found for bbox."}

        # robust asset matching
        red_href = None
        nir_href = None
        try:
            red_href = get_band_asset(scene, ["B04", "red", "red-jp2", "red.tif", "visual"])
        except KeyError:
            # fallback - check list and pick a red-like key
            for k in scene.assets.keys():
                if "red" in k.lower():
                    red_href = scene.assets[k]["href"]
                    break
        try:
            nir_href = get_band_asset(scene, ["B08", "nir", "nir-jp2", "nir.tif"])
        except KeyError:
            for k in scene.assets.keys():
                if "nir" in k.lower():
                    nir_href = scene.assets[k]["href"]
                    break

        if not red_href or not nir_href:
            return {"ok": False, "error": f"Could not find both red/nir assets. Assets: {list(scene.assets.keys())}"}

        # download to temp files (small-ish COGs)
        red_tmp = os.path.join(TEMP_DIR, "red.tif")
        nir_tmp = os.path.join(TEMP_DIR, "nir.tif")
        download_to_file(red_href, red_tmp)
        download_to_file(nir_href, nir_tmp)

        # read cropped arrays using bbox (we expect hrefs are global COGs; if downloads were full files, crop locally)
        # read via rasterio directly (local files now)
        with rasterio.open(red_tmp) as rsrc:
            # compute window from bbox in same CRS as file
            window = rasterio.windows.from_bounds(*bbox, transform=rsrc.transform)
            red = rsrc.read(1, window=window, boundless=True, fill_value=0).astype(np.float32)
            bounds = rasterio.windows.bounds(window, rsrc.transform)
        with rasterio.open(nir_tmp) as nsrc:
            window_n = rasterio.windows.from_bounds(*bbox, transform=nsrc.transform)
            nir = nsrc.read(1, window=window_n, boundless=True, fill_value=0).astype(np.float32)

        ndvi = compute_ndvi_from_arrays(red, nir)
        save_path, bounds_path = save_ndvi_png_and_bounds(ndvi, bounds)

        return {"ok": True, "png": save_path, "bounds": bounds_path, "scene": scene.id}
    except Exception as e:
        return {"ok": False, "error": str(e)}
