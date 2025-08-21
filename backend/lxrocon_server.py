# backend/lxrocon_server.py
import subprocess
import json
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

# Paths
LXRMOUNT_PATH = Path(__file__).parent / "lxrmount"

app = FastAPI(title="LX RoCon API", version="1.0")

# CORS for localhost testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/track")
def track_satellite(satellite: str = Query(..., description="Satellite name or NORAD ID")):
    """
    Calls lxrmount to track a satellite and returns the output.
    Example: GET /track?satellite=ISS
    """
    try:
        cmd = [
            "python", str(LXRMOUNT_PATH / "lxrmount.py"),
            "--track", satellite
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return {"satellite": satellite, "output": result.stdout}

    except subprocess.CalledProcessError as e:
        return {"error": e.stderr or str(e)}

@app.get("/list")
def list_satellites():
    """
    Lists satellites known to LX RoCon (example wrapper).
    """
    try:
        cmd = [
            "python", str(LXRMOUNT_PATH / "lxrmount.py"),
            "--list"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        satellites = result.stdout.strip().split("\n")
        return {"satellites": satellites}

    except subprocess.CalledProcessError as e:
        return {"error": e.stderr or str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5100)
