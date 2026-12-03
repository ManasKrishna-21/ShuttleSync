import os

# ─────────────────────────────────────────────
#  ShuttleSync Configuration
# ─────────────────────────────────────────────

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_env_file(path: str) -> None:
    """Load key=value pairs from a .env file into os.environ if not already set."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


_load_env_file(os.path.join(BASE_DIR, ".env"))

# Google Maps JavaScript API key (client-side only)
# Set GOOGLE_MAPS_API_KEY in .env or environment variables
GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")

# Database
DATABASE_PATH = os.path.join(BASE_DIR, "database.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")

# Flask server
HOST = os.environ.get("HOST", "0.0.0.0")   # Bind to all interfaces — accessible on local LAN
PORT = int(os.environ.get("PORT", 5000))
DEBUG = os.environ.get("DEBUG", "True").lower() in ("1", "true", "yes")

# Location update interval expected from driver (seconds)
DRIVER_UPDATE_INTERVAL = 30

# Student polling interval (seconds) — informational, enforced client-side
STUDENT_POLL_INTERVAL = 90

# Arrival threshold: how close (metres) the bus must be to a stop to count as "at stop"
STOP_ARRIVAL_RADIUS_METRES = 150

# Secret key for session signing (set SECRET_KEY in .env)
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-env")
