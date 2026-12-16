"""
routes/driver_api.py — Driver-facing API blueprint.
All endpoints require a valid driver session (driver_code in JSON body for MVP).
"""

import os
import time
import tempfile
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from models.user import authenticate_driver, get_driver_by_code, get_students_for_bus
from models.bus import set_bus_status, insert_location
from models.trip import create_trip, get_active_trip, end_trip
from models.route import get_route_by_bus
from services.location_service import process_location_update
from services.passenger_service import board_student, exit_student, get_current_passengers
from services.history_tracker import record_completed_trip
from services.audio_classifier import classify_audio
from services.sos_service import trigger_sos

driver_bp = Blueprint("driver", __name__, url_prefix="/api/driver")

# ── SOS cooldown tracker  (bus_id → epoch seconds of last alert) ──────────
_sos_last_trigger: dict[int, float] = {}
SOS_COOLDOWN_SECONDS = 30     # 30 seconds between auto-SOS alerts to prevent spam


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── POST /api/driver/login ───────────────────────────────────────────────────
@driver_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True) or {}
    code = data.get("driver_id", "").strip().upper()
    pw   = data.get("password", "")

    if not code or not pw:
        return jsonify({"success": False, "error": "driver_id and password required"}), 400

    driver = authenticate_driver(code, pw)
    if not driver:
        return jsonify({"success": False, "error": "Invalid credentials"}), 401

    route = get_route_by_bus(driver["bus_id"])
    return jsonify({
        "success":    True,
        "driver_id":  driver["id"],
        "driver_code": driver["driver_code"],
        "name":       driver["full_name"],
        "bus_id":     driver["bus_id"],
        "bus_number": driver["bus_number"],
        "route_name": route["route_name"] if route else None,
        "route_id":   route["id"] if route else None,
    })


# ── POST /api/driver/start_route ─────────────────────────────────────────────
@driver_bp.route("/start_route", methods=["POST"])
def start_route():
    data      = request.get_json(force=True) or {}
    driver_id = data.get("driver_id")
    bus_id    = data.get("bus_id")
    direction = data.get("direction", "inbound")

    if not driver_id or not bus_id:
        return jsonify({"success": False, "error": "driver_id and bus_id required"}), 400

    existing = get_active_trip(bus_id)
    if existing:
        return jsonify({"success": True, "trip_id": existing["id"], "already_active": True})

    trip_id = create_trip(bus_id, driver_id, _utc_now(), direction)
    set_bus_status(bus_id, "active")
    return jsonify({"success": True, "trip_id": trip_id, "started_at": _utc_now()})


# ── POST /api/driver/update_location ─────────────────────────────────────────
@driver_bp.route("/update_location", methods=["POST"])
def update_location():
    data   = request.get_json(force=True) or {}
    bus_id = data.get("bus_id")
    lat    = data.get("latitude")
    lon    = data.get("longitude")
    speed  = data.get("speed_kmh", 0)

    if bus_id is None or lat is None or lon is None:
        return jsonify({"success": False, "error": "bus_id, latitude, longitude required"}), 400

    ts = _utc_now()
    insert_location(bus_id, lat, lon, speed, ts)

    route = get_route_by_bus(bus_id)
    if route:
        info = process_location_update(bus_id, lat, lon, route["id"])
    else:
        info = {}

    return jsonify({"success": True, "timestamp": ts, "location_info": info})


# ── POST /api/driver/passenger_board ─────────────────────────────────────────
@driver_bp.route("/passenger_board", methods=["POST"])
def passenger_board():
    data       = request.get_json(force=True) or {}
    bus_id     = data.get("bus_id")
    student_id = data.get("student_id")
    stop_id    = data.get("stop_id")

    trip = get_active_trip(bus_id) if bus_id else None
    if not trip:
        return jsonify({"success": False, "error": "No active trip for this bus"}), 400

    result = board_student(trip["id"], student_id, stop_id)
    return jsonify(result)


# ── POST /api/driver/passenger_exit ──────────────────────────────────────────
@driver_bp.route("/passenger_exit", methods=["POST"])
def passenger_exit():
    data       = request.get_json(force=True) or {}
    bus_id     = data.get("bus_id")
    student_id = data.get("student_id")
    stop_id    = data.get("stop_id")

    trip = get_active_trip(bus_id) if bus_id else None
    if not trip:
        return jsonify({"success": False, "error": "No active trip for this bus"}), 400

    result = exit_student(trip["id"], student_id, stop_id)
    return jsonify(result)


# ── POST /api/driver/end_route ────────────────────────────────────────────────
@driver_bp.route("/end_route", methods=["POST"])
def end_route():
    data   = request.get_json(force=True) or {}
    bus_id = data.get("bus_id")

    trip = get_active_trip(bus_id) if bus_id else None
    if not trip:
        return jsonify({"success": False, "error": "No active trip found"}), 400

    end_trip(trip["id"], _utc_now(), trip["passenger_count"] or 0)
    set_bus_status(bus_id, "inactive")
    record_completed_trip(trip["id"])

    return jsonify({"success": True, "trip_id": trip["id"], "ended_at": _utc_now()})


# ── GET /api/driver/students ──────────────────────────────────────────────────
@driver_bp.route("/students", methods=["GET"])
def get_students():
    bus_id = request.args.get("bus_id", type=int)
    if not bus_id:
        return jsonify({"success": False, "error": "bus_id required"}), 400
    students = get_students_for_bus(bus_id)
    return jsonify({"success": True, "students": students})


# ── GET /api/driver/passengers ────────────────────────────────────────────────
@driver_bp.route("/passengers", methods=["GET"])
def current_passengers():
    bus_id = request.args.get("bus_id", type=int)
    trip   = get_active_trip(bus_id) if bus_id else None
    if not trip:
        return jsonify({"success": False, "passengers": []})
    passengers = get_current_passengers(trip["id"])
    return jsonify({"success": True, "count": len(passengers), "passengers": passengers})


# ── POST /api/driver/audio_check ──────────────────────────────────────────────
@driver_bp.route("/audio_check", methods=["POST"])
def audio_check():
    """
    Receive a 5-second audio blob from the driver's phone, classify it,
    and trigger SOS if an emergency class is detected (above threshold).

    Request: multipart/form-data with fields:
      - audio  : audio blob (webm/ogg/wav)
      - bus_id : int

    Response JSON:
      { success, is_emergency, alert_type, alert_id, message }
    """
    bus_id = request.form.get("bus_id", type=int)
    if not bus_id:
        return jsonify({"success": False, "error": "bus_id required"}), 400

    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify({"success": False, "error": "No audio file provided"}), 400

    # Detect the actual format from the uploaded filename or content-type.
    # The frontend sends a genuine WAV blob named "audio.wav", so default to .wav.
    uploaded_name = audio_file.filename or "audio.wav"
    _, ext = os.path.splitext(uploaded_name)
    suffix = ext.lower() if ext else ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix,
                                     dir=tempfile.gettempdir(), prefix="sos_") as tmp:
        audio_file.save(tmp.name)
        tmp_path = tmp.name

    try:
        # ── Classify ──────────────────────────────────────────────────────
        result = classify_audio(tmp_path)
        print(f"DEBUG /audio_check result: {result}", flush=True)

        # Only treat as 'classifier unavailable' if it's NOT an emergency
        # (the heuristic fallback sets error= for debug info but IS a real emergency)
        if result.get("error") and not result.get("is_emergency"):
            # Model not available and no heuristic trigger — clean up and return safe default
            os.unlink(tmp_path)
            return jsonify({
                "success":      True,
                "is_emergency": False,
                "alert_type":   "normal",
                "alert_id":     None,
                "message":      f"classifier unavailable: {result['error']}",
            })

        if not result["is_emergency"]:
            # Normal audio — delete immediately (privacy)
            os.unlink(tmp_path)
            return jsonify({
                "success":      True,
                "is_emergency": False,
                "alert_type":   result["class_name"],
                "confidence":   result["confidence"],
                "alert_id":     None,
                "message":      "Normal audio — no action taken",
            })

        # ── Emergency detected — check cooldown ───────────────────────────
        now        = time.time()
        last_alert = _sos_last_trigger.get(bus_id, 0)
        if (now - last_alert) < SOS_COOLDOWN_SECONDS:
            remaining = int(SOS_COOLDOWN_SECONDS - (now - last_alert))
            os.unlink(tmp_path)
            return jsonify({
                "success":      True,
                "is_emergency": False,
                "alert_type":   result["class_name"],
                "alert_id":     None,
                "message":      f"Cooldown active — next alert in {remaining}s",
            })

        # ── Persist emergency clip (keep file) ───────────────────────────
        clips_dir   = os.path.join(os.path.dirname(os.path.dirname(__file__)), "audio_clips")
        os.makedirs(clips_dir, exist_ok=True)
        saved_name  = f"bus{bus_id}_{_utc_now().replace(':', '-')}{suffix}"
        saved_path  = os.path.join(clips_dir, saved_name)
        os.rename(tmp_path, saved_path)

        # ── Trigger SOS pipeline ─────────────────────────────────────────
        sos_result = trigger_sos(
            bus_id     = bus_id,
            alert_type = result["class_name"],
            confidence = result["confidence"],
            audio_path = saved_path,
        )

        _sos_last_trigger[bus_id] = now

        return jsonify({
            "success":      True,
            "is_emergency": True,
            "alert_type":   result["class_name"],
            "confidence":   result["confidence"],
            "alert_id":     sos_result.get("alert_id"),
            "message":      "SOS triggered — emergency alert sent",
        })

    except Exception as e:
        # Something went wrong — clean up temp file if still around
        if os.path.exists(tmp_path):
            try: os.unlink(tmp_path)
            except: pass
        return jsonify({"success": False, "error": str(e)}), 500


# ── POST /api/driver/manual_sos ───────────────────────────────────────────────
@driver_bp.route("/manual_sos", methods=["POST"])
def manual_sos():
    """
    Driver presses the big red SOS button.
    Bypasses the ML model entirely — triggers SOS immediately.

    Request JSON: { "bus_id": int }
    """
    data   = request.get_json(force=True) or {}
    bus_id = data.get("bus_id")
    if not bus_id:
        return jsonify({"success": False, "error": "bus_id required"}), 400

    now        = time.time()
    last_alert = _sos_last_trigger.get(bus_id, 0)
    if (now - last_alert) < SOS_COOLDOWN_SECONDS:
        remaining = int(SOS_COOLDOWN_SECONDS - (now - last_alert))
        return jsonify({
            "success": False,
            "error":   f"Cooldown active — cooldown resets in {remaining}s",
        }), 429

    sos_result = trigger_sos(
        bus_id     = bus_id,
        alert_type = "manual",
        confidence = None,
        audio_path = None,
    )
    _sos_last_trigger[bus_id] = now

    return jsonify({
        "success":  True,
        "alert_id": sos_result.get("alert_id"),
        "message":  "Manual SOS triggered",
    })
