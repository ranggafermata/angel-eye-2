import os
import numpy as np
import rasterio
from rasterio.enums import Resampling
from pystac_client import Client
import requests
from PIL import Image
import json

# ========== CONFIG ==========
# Bounding box (min_lon, min_lat, max_lon, max_lat)
bbox = [2.252, 48.816, 2.422, 48.902]  # Example: Bandung area

# Date range
date_range = "2025-01-01/2025-08-09"

# Output paths
OUTPUT_PNG = "frontend/public_map/assets/ndvi_output.png"
OUTPUT_BOUNDS = "frontend/public_map/assets/ndvi_bounds.json"

# Sentinel-2 STAC endpoint
STAC_URL = "https://earth-search.aws.element84.com/v1"

# ============================

def get_band_asset(scene, band_prefixes):
    """
    Find correct band asset href (handles variations like 'B04', 'B08', 'red', 'nir').
    """
    for prefix in band_prefixes:
        for key, asset in scene.assets.items():
            if prefix.lower() == key.lower() or prefix.lower() in key.lower():
                return asset["href"]
    available_keys = list(scene.assets.keys())
    raise KeyError(f"No asset found for {band_prefixes}. Available keys: {available_keys}")

def download_band(band_url, output_path):
    print(f"[INFO] Downloading {band_url} ...")
    r = requests.get(band_url, stream=True)
    if r.status_code != 200:
        raise RuntimeError(f"Failed to download band from {band_url}")
    with open(output_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    print(f"[INFO] Saved {output_path}")

def calculate_ndvi(red_path, nir_path):
    print("[INFO] Calculating NDVI...")
    with rasterio.open(red_path) as red_src, rasterio.open(nir_path) as nir_src:
        # Resample NIR to match RED if necessary
        if red_src.shape != nir_src.shape:
            print("[INFO] Resampling NIR band to match RED resolution...")
            data_nir = nir_src.read(
                out_shape=(
                    nir_src.count,
                    red_src.height,
                    red_src.width
                ),
                resampling=Resampling.bilinear
            )
            data_nir = data_nir.astype(np.float32)
        else:
            data_nir = nir_src.read().astype(np.float32)

        data_red = red_src.read().astype(np.float32)

        # NDVI calculation
        np.seterr(divide='ignore', invalid='ignore')
        ndvi = (data_nir - data_red) / (data_nir + data_red)

        # Normalize to 0-255
        ndvi_normalized = ((ndvi + 1) / 2 * 255).astype(np.uint8)

        # Save as PNG
        img = Image.fromarray(ndvi_normalized[0], mode="L")
        img.save(OUTPUT_PNG)
        print(f"[SUCCESS] NDVI image saved to {OUTPUT_PNG}")

        # Save bounds for map overlay
        bounds = red_src.bounds
        ndvi_bounds = {
            "west": bounds.left,
            "south": bounds.bottom,
            "east": bounds.right,
            "north": bounds.top
        }
        with open(OUTPUT_BOUNDS, "w") as f:
            json.dump(ndvi_bounds, f)
        print(f"[SUCCESS] NDVI bounds saved to {OUTPUT_BOUNDS}")

if __name__ == "__main__":
    print("[INFO] Connecting to STAC catalog...")
    catalog = Client.open(STAC_URL, ignore_conformance=True)


    print(f"[INFO] Searching Sentinel-2 L2A imagery for {bbox} between {date_range}...")
    search = catalog.search(
        collections=["sentinel-s2-l2a-cogs"],
        bbox=bbox,
        datetime=date_range,
        limit=1
    )

    items = list(search.get_items())
    if not items:
        raise ValueError("No Sentinel-2 scenes found for the given AOI/date range.")

    scene = items[0]
    print(f"[INFO] Found scene: {scene.id}")

    # Get band URLs
    red_href = get_band_asset(scene, ["B04", "red"])
    nir_href = get_band_asset(scene, ["B08", "nir"])

    print(f"[INFO] Using RED band: {red_href}")
    print(f"[INFO] Using NIR band: {nir_href}")

    # Download temporary files
    os.makedirs("temp_bands", exist_ok=True)
    red_path = os.path.join("temp_bands", "red.tif")
    nir_path = os.path.join("temp_bands", "nir.tif")

    download_band(red_href, red_path)
    download_band(nir_href, nir_path)

    # Process NDVI
    calculate_ndvi(red_path, nir_path)

    print("[DONE] NDVI processing complete.")
