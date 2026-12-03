import os

# ─────────────────────────────────────────────
#  ShuttleSync Configuration
# ─────────────────────────────────────────────

# Google Maps JavaScript API key (client-side only)
# Obtain from https://console.cloud.google.com/google/maps-apis/
GOOGLE_MAPS_API_KEY = "AIzaSyAh5PlpE2o0sc1zpPzv3PpG1OdPFG8c1lg"

# Database
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "database.db")
SCHEMA_PATH   = os.path.join(BASE_DIR, "schema.sql")

# Flask server
HOST = "0.0.0.0"   # Bind to all interfaces — accessible on local LAN
PORT = 5000
DEBUG = True        # Set to False in production

# Location update interval expected from driver (seconds)
DRIVER_UPDATE_INTERVAL = 30

# Student polling interval (seconds) — informational, enforced client-side
STUDENT_POLL_INTERVAL = 90

# Arrival threshold: how close (metres) the bus must be to a stop to count as "at stop"
STOP_ARRIVAL_RADIUS_METRES = 150

# Secret key for session signing (change before production)
SECRET_KEY = "shuttlesync-dev-secret-key-change-me"
