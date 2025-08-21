from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import rasterio
import numpy as np
import os

app = FastAPI()

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # allow all for local dev
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Paths
ASSETS_DIR = r"C:\Satcom Analyzer\frontend\public_map\assets"
OUTPUT_PATH = os.path.join(ASSETS_DIR, "ndvi_output.tiff")

@app.get("/generate-ndvi")
async def generate_ndvi(
    red_path: str = Query(..., description="Path to RED band"),
    nir_path: str = Query(..., description="Path to NIR band"),
):
    try:
        with rasterio.open(red_path) as red_src, rasterio.open(nir_path) as nir_src:
            red = red_src.read(1).astype("float32")
            nir = nir_src.read(1).astype("float32")
            ndvi = (nir - red) / (nir + red)
            ndvi[np.isinf(ndvi)] = np.nan

            profile = red_src.profile
            profile.update(dtype=rasterio.float32, count=1)

            with rasterio.open(OUTPUT_PATH, "w", **profile) as dst:
                dst.write(ndvi, 1)

        # Return public URL (relative to frontend server)
        return JSONResponse({"ndvi_url": "/assets/ndvi_output.tiff"})

    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
