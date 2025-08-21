# backend/opengts_bridge.py
import os
from typing import Optional
from datetime import datetime, timedelta

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseSettings
from sqlalchemy import create_engine, text
from geojson import Feature, FeatureCollection, Point

# ========== CONFIG ==========
class Settings(BaseSettings):
    DB_URL: str = "mysql+pymysql://gts:gts@localhost:3306/opengts"  # edit to match your DB
    # Table/column names for your OpenGTS deployment; adjust if different
    POS_TABLE: str = "positions"          # <--- replace with actual table
    DEVICE_ID_COL: str = "device_id"
    LAT_COL: str = "latitude"
    LON_COL: str = "longitude"
    TIME_COL: str = "timestamp"           # datetime stored
    # Fallback limits
    DEFAULT_LIMIT: int = 500

settings = Settings()

# ========== APP ==========
app = FastAPI(title="OpenGTS Bridge")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# SQL engine
engine = create_engine(settings.DB_URL, pool_pre_ping=True)

def list_tables():
    with engine.connect() as c:
        res = c.execute(text("SHOW TABLES"))
        return [r[0] for r in res.fetchall()]

@app.get("/_tables")
def _debug_tables():
    """Debug helper to show DB tables (useful to discover table names)."""
    try:
        return {"tables": list_tables()}
    except Exception as e:
        raise HTTPException(500, str(e))

@app.get("/devices")
def devices(limit: int = Query(200, ge=1, le=5000)):
    """Return distinct device ids (latest seen), simple helper."""
    q = text(f"""
        SELECT DISTINCT {settings.DEVICE_ID_COL} as device_id
        FROM {settings.POS_TABLE}
        ORDER BY {settings.TIME_COL} DESC
        LIMIT :limit
    """)
    with engine.connect() as conn:
        rows = conn.execute(q, {"limit": limit}).fetchall()
    return {"devices": [r["device_id"] for r in rows]}

@app.get("/tracks")
def get_tracks(
    device: Optional[str] = Query(None, description="device id to filter"),
    bbox: Optional[str] = Query(None, description="bbox=minLon,minLat,maxLon,maxLat"),
    minutes: int = Query(60, description="minutes back to fetch"),
    limit: int = Query(200, ge=1, le=2000)
):
    """
    Return recent positions as GeoJSON FeatureCollection.
    Configure column/table names in the Settings at top of file.
    """
    # parse bbox if provided
    bbox_clause = ""
    params = {"minutes": minutes, "limit": limit}
    if bbox:
        try:
            minLon, minLat, maxLon, maxLat = map(float, bbox.split(","))
            bbox_clause = f"AND {settings.LON_COL} BETWEEN :minLon AND :maxLon AND {settings.LAT_COL} BETWEEN :minLat AND :maxLat"
            params.update({"minLon": minLon, "minLat": minLat, "maxLon": maxLon, "maxLat": maxLat})
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid bbox format, expected minLon,minLat,maxLon,maxLat")

    device_clause = ""
    if device:
        device_clause = f"AND {settings.DEVICE_ID_COL} = :device"
        params["device"] = device

    time_cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    params["time_cutoff"] = time_cutoff

    # IMPORTANT: adapt this query to your actual OpenGTS positions table structure!
    sql = text(f"""
        SELECT
            {settings.DEVICE_ID_COL} as device_id,
            {settings.LAT_COL} as lat,
            {settings.LON_COL} as lon,
            {settings.TIME_COL} as ts
        FROM {settings.POS_TABLE}
        WHERE {settings.TIME_COL} >= :time_cutoff
        {device_clause}
        {bbox_clause}
        ORDER BY {settings.TIME_COL} DESC
        LIMIT :limit
    """)

    try:
        with engine.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    features = []
    seen = set()
    for r in rows:
        if r["lat"] is None or r["lon"] is None:
            continue
        # Deduplicate by device+timestamp
        key = (r["device_id"], str(r["ts"]))
        if key in seen:
            continue
        seen.add(key)
        feat = Feature(geometry=Point((float(r["lon"]), float(r["lat"]))),
                       properties={"device": r["device_id"], "ts": r["ts"].isoformat()})
        features.append(feat)

    return FeatureCollection(features)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5200)
