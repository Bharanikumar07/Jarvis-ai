"""CivicLens backend configuration and constants."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

DATABASE_PATH = Path(os.getenv("CIVICLENS_DB_PATH", str(BASE_DIR / "database" / "civiclens.db")))
UPLOAD_FOLDER = Path(os.getenv("CIVICLENS_UPLOAD_DIR", str(BASE_DIR / "uploads")))
MAX_UPLOAD_BYTES = int(os.getenv("CIVICLENS_MAX_UPLOAD_MB", "10")) * 1024 * 1024

ALLOWED_UPLOAD_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp", ".pdf", ".wav", ".mp3", ".ogg", ".webm", ".m4a"})

DEPARTMENTS = (
    "Water Supply",
    "Electricity",
    "Roads and Transportation",
    "Sanitation",
    "Public Health",
    "Public Safety",
    "Municipal Administration",
    "Other",
)

URGENCY_LEVELS = ("Critical", "High", "Medium", "Low")

STATUS_STAGES = ("Received", "Assigned", "In progress", "Resolved")

LOW_CONFIDENCE_THRESHOLD = 0.60
DUPLICATE_SIMILARITY_THRESHOLD = 0.42

# Role tokens for lightweight prototype RBAC (override via .env in production)
CLERK_API_TOKEN = os.getenv("CIVICLENS_CLERK_TOKEN", "clerk-demo-token")
OFFICER_API_TOKEN = os.getenv("CIVICLENS_OFFICER_TOKEN", "officer-demo-token")

# Chennai areas with both real lat/lng (for Leaflet/OSM) and SVG coordinates (for fallback map)
LOCATIONS_CATALOG = [
    {"name": "Velachery", "zone": "South Chennai", "lat": 12.9756, "lng": 80.2207, "svg_x": 150, "svg_y": 220},
    {"name": "T. Nagar", "zone": "Central Chennai", "lat": 13.0418, "lng": 80.2341, "svg_x": 230, "svg_y": 140},
    {"name": "Adyar", "zone": "South Chennai", "lat": 13.0012, "lng": 80.2565, "svg_x": 330, "svg_y": 250},
    {"name": "Tambaram", "zone": "Suburban South", "lat": 12.9249, "lng": 80.1000, "svg_x": 90, "svg_y": 330},
    {"name": "Anna Nagar", "zone": "North-West Chennai", "lat": 13.0850, "lng": 80.2101, "svg_x": 170, "svg_y": 60},
    {"name": "Guindy", "zone": "South-Central", "lat": 13.0067, "lng": 80.2206, "svg_x": 195, "svg_y": 190},
    {"name": "Mylapore", "zone": "Central-East", "lat": 13.0368, "lng": 80.2676, "svg_x": 360, "svg_y": 165},
    {"name": "Perambur", "zone": "North Chennai", "lat": 13.1187, "lng": 80.2332, "svg_x": 245, "svg_y": 45},
    {"name": "Porur", "zone": "West Chennai", "lat": 13.0382, "lng": 80.1565, "svg_x": 100, "svg_y": 155},
    {"name": "Sholinganallur", "zone": "OMR Corridor", "lat": 12.9010, "lng": 80.2279, "svg_x": 295, "svg_y": 345},
]
