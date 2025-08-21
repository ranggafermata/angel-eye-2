import rasterio
import numpy as np
import json
from matplotlib import pyplot as plt
from matplotlib import colors

# Paths
B04_PATH = "frontend/public_map/assets/B04.tiff"  # Red
B08_PATH = "frontend/public_map/assets/B08.tiff"  # NIR
OUTPUT_PNG = "frontend/public_map/assets/ndvi_output.png"
OUTPUT_BOUNDS = "frontend/public_map/assets/ndvi_bounds.json"

def calculate_ndvi(red_band_path, nir_band_path):
    with rasterio.open(red_band_path) as red_src, rasterio.open(nir_band_path) as nir_src:
        red = red_src.read(1).astype('float32')
        nir = nir_src.read(1).astype('float32')
        bounds = red_src.bounds

        # NDVI calculation
        np.seterr(divide='ignore', invalid='ignore')
        ndvi = (nir - red) / (nir + red)
        ndvi = np.nan_to_num(ndvi, nan=-1)

        return ndvi, bounds

def save_ndvi_image(ndvi, output_path):
    cmap = plt.cm.YlGn
    norm = colors.Normalize(vmin=-1, vmax=1)

    # Normalize manually so we can save without 'norm' kwarg
    ndvi_normalized = norm(ndvi)

    plt.imsave(output_path, ndvi_normalized, cmap=cmap)
    print(f"[INFO] Saved NDVI PNG to {output_path}")

def save_bounds(bounds, output_path):
    bounds_dict = {
        "minX": bounds.left,
        "minY": bounds.bottom,
        "maxX": bounds.right,
        "maxY": bounds.top
    }
    with open(output_path, 'w') as f:
        json.dump(bounds_dict, f)
    print(f"[INFO] Saved NDVI bounds to {output_path}")

if __name__ == "__main__":
    ndvi, bounds = calculate_ndvi(B04_PATH, B08_PATH)
    save_ndvi_image(ndvi, OUTPUT_PNG)
    save_bounds(bounds, OUTPUT_BOUNDS)
    print("[SUCCESS] NDVI processing complete.")
