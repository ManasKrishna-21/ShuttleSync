"""
services/sos_service.py — SOS Alert Orchestration Service
==========================================================
Handles everything after audio_classifier returns an emergency class.

Functions:
  check_silence(audio_path)          → bool  (True = audio went quiet after sound)
  get_current_bus_location(bus_id)   → "Optional[dict]"
  save_alert_to_db(...)              → int (alert_id)
  trigger_sos(bus_id, alert_type, confidence, audio_path)  → dict
"""

import os
import logging
import numpy as np
from datetime import datetime, timezone

from database import get_db, fetchone
from models.trip import get_active_trip

logger = logging.getLogger(__name__)

# ── Constants ───────────────────────────────────────────────────────────────
SILENCE_RMS_THRESHOLD = 0.005   # RMS energy below this = "silence" (lowered to be less strict)
SAMPLE_RATE           = 22050
DURATION              = 5       # must match training


# ── Utility ──────────────────────────────────────────────────────────────────
def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── 1. Silence Check ────────────────────────────────────────────────────────
def check_silence(audio_path: str) -> bool:
    """
    Compute RMS energy of the second half of the audio clip.
    If it drops below SILENCE_RMS_THRESHOLD → environment went quiet → crash indicator.
    Returns True (silent) or False (still noisy).
    Defaults to False if librosa is unavailable.
    """
    try:
        import librosa
        y, _ = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
        # Only analyze the second half (post-impact silence)
        halfway = len(y) // 2
        second_half = y[halfway:]
        rms = float(np.sqrt(np.mean(second_half ** 2)))
        is_silent = rms < SILENCE_RMS_THRESHOLD
        logger.debug(f"Silence check RMS={rms:.4f} → silent={is_silent}")
        return is_silent
    except Exception as e:
        logger.warning(f"Silence check failed: {e}")
        return False


# ── 2. Get Current Bus Location ──────────────────────────────────────────────
def get_current_bus_location(bus_id: int) -> "Optional[dict]":
    """Return the most recent GPS location for a bus."""
    with get_db() as db:
        row = fetchone(db, """
            SELECT latitude, longitude, timestamp
            FROM bus_locations
            WHERE bus_id = ?
            ORDER BY timestamp DESC
            LIMIT 1
        """, (bus_id,))
    return dict(row) if row else None


# ── 3. Save Alert to DB ──────────────────────────────────────────────────────
def save_alert_to_db(
    bus_id:     int,
    trip_id:    "Optional[int]",
    lat:        "Optional[float]",
    lon:        "Optional[float]",
    audio_path: "Optional[str]",
    alert_type: str,
    confidence: "Optional[float]",
) -> int:
    """
    Insert emergency record and flip buses.emergency_status = 1.
    Returns the new alert_id.
    """
    ts  = _utc_now()
    with get_db() as db:
        cursor = db.execute("""
            INSERT INTO emergency_alerts
              (bus_id, trip_id, latitude, longitude, audio_path, alert_type, confidence, timestamp, is_resolved)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
        """, (bus_id, trip_id, lat, lon, audio_path, alert_type, confidence, ts))
        alert_id = cursor.lastrowid

        # Flip bus emergency flag
        db.execute(
            "UPDATE buses SET emergency_status = 1 WHERE id = ?", (bus_id,)
        )

    logger.info(
        f"SOS ALERT #{alert_id} saved: bus={bus_id} type={alert_type} "
        f"confidence={confidence} lat={lat} lon={lon}"
    )
    return alert_id


# ── 4. Resolve Alert ────────────────────────────────────────────────────────
def resolve_alert(alert_id: int) -> bool:
    """Mark an alert as resolved and clear the bus emergency_status."""
    with get_db() as db:
        row = fetchone(db, "SELECT bus_id FROM emergency_alerts WHERE id = ?", (alert_id,))
        if not row:
            return False
        bus_id = row["bus_id"]
        db.execute("UPDATE emergency_alerts SET is_resolved = 1 WHERE id = ?", (alert_id,))
        # Only clear emergency_status if no other ACTIVE alerts for this bus
        active = fetchone(db, """
            SELECT COUNT(*) as cnt FROM emergency_alerts
            WHERE bus_id = ? AND is_resolved = 0
        """, (bus_id,))
        if active and active["cnt"] == 0:
            db.execute("UPDATE buses SET emergency_status = 0 WHERE id = ?", (bus_id,))

    logger.info(f"Alert #{alert_id} resolved for bus {bus_id}")
    return True


# ── 5. Get Active Alerts ─────────────────────────────────────────────────────
def get_active_alerts() -> list:
    """Return all unresolved emergency alerts with bus info."""
    with get_db() as db:
        from database import fetchall
        rows = fetchall(db, """
            SELECT ea.id, ea.bus_id, b.bus_number,
                   ea.trip_id, ea.latitude, ea.longitude,
                   ea.audio_path, ea.alert_type, ea.confidence,
                   ea.timestamp, ea.is_resolved
            FROM emergency_alerts ea
            JOIN buses b ON b.id = ea.bus_id
            WHERE ea.is_resolved = 0
            ORDER BY ea.timestamp DESC
        """)
    return [dict(r) for r in rows]


# ── 6. Main Trigger Orchestrator ─────────────────────────────────────────────
def trigger_sos(
    bus_id:     int,
    alert_type: str,
    confidence: "Optional[float]" = None,
    audio_path: "Optional[str]"  = None,
) -> dict:
    """
    Full SOS pipeline:
      1. Get current GPS coordinates
      2. For 'crash' only: additionally verify with silence check
      3. Persist alert to database
      4. Return structured response for the endpoint

    Returns:
        { "success": bool, "alert_id": int, "lat": float, "lon": float }
    """
    location = get_current_bus_location(bus_id)
    lat = location["latitude"]  if location else None
    lon = location["longitude"] if location else None

    # For crash detections the silence check is informational only — never blocks the SOS
    if alert_type == "crash" and audio_path and os.path.exists(audio_path):
        try:
            silent = check_silence(audio_path)
            logger.info(f"Crash + silence check → silent={silent} (bus {bus_id}) — proceeding regardless")
        except Exception as e:
            logger.warning(f"Silence check skipped: {e}")

    # Get active trip for reference
    trip = get_active_trip(bus_id)
    trip_id = trip["id"] if trip else None

    # Decide whether to keep the audio clip
    saved_audio_path = audio_path if audio_path and os.path.exists(audio_path) else None

    alert_id = save_alert_to_db(
        bus_id=bus_id,
        trip_id=trip_id,
        lat=lat,
        lon=lon,
        audio_path=saved_audio_path,
        alert_type=alert_type,
        confidence=confidence,
    )

    return {
        "success":  True,
        "alert_id": alert_id,
        "bus_id":   bus_id,
        "lat":      lat,
        "lon":      lon,
        "alert_type": alert_type,
    }
