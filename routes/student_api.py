"""
routes/student_api.py — Student-facing API blueprint.
"""

from flask import Blueprint, request, jsonify
from models.user import authenticate_student
from models.bus import get_latest_location, get_bus_by_id
from models.trip import get_active_trip
from models.route import get_route_by_bus, get_stops_for_route
from services.eta_service import eta_to_stop, eta_to_college, scheduled_eta_to_stop, scheduled_eta_to_college

student_bp = Blueprint("student", __name__, url_prefix="/api/student")


# ── POST /api/student/login ───────────────────────────────────────────────────
@student_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True) or {}
    code = data.get("student_id", "").strip().upper()
    pw   = data.get("password", "")

    if not code or not pw:
        return jsonify({"success": False, "error": "student_id and password required"}), 400

    student = authenticate_student(code, pw)
    if not student:
        return jsonify({"success": False, "error": "Invalid credentials"}), 401

    return jsonify({
        "success":      True,
        "student_id":   student["id"],
        "student_code": student["student_code"],
        "name":         student["full_name"],
        "bus_id":       student["bus_id"],
        "bus_number":   student["bus_number"],
        "stop_id":      student["stop_id"],
        "stop_name":    student["stop_name"],
        "stop_order":   student["stop_order"],
        "stop_lat":     student["stop_lat"],
        "stop_lon":     student["stop_lon"],
        "route_id":     student["route_id"],
        "route_name":   student["route_name"],
    })


# ── GET /api/student/bus_location ─────────────────────────────────────────────
@student_bp.route("/bus_location", methods=["GET"])
def bus_location():
    bus_id = request.args.get("bus_id", type=int)
    if not bus_id:
        return jsonify({"success": False, "error": "bus_id required"}), 400

    loc = get_latest_location(bus_id)
    if not loc:
        return jsonify({"success": True, "location": None, "message": "No location data yet"})

    return jsonify({"success": True, "location": loc})


# ── GET /api/student/eta ──────────────────────────────────────────────────────
@student_bp.route("/eta", methods=["GET"])
def eta():
    bus_id     = request.args.get("bus_id", type=int)
    stop_order = request.args.get("stop_order", type=int)
    route_id   = request.args.get("route_id", type=int)

    if not all([bus_id, stop_order, route_id]):
        return jsonify({"success": False, "error": "bus_id, stop_order, route_id required"}), 400

    loc = get_latest_location(bus_id)
    trip = get_active_trip(bus_id)

    if not loc or not trip:
        # Bus not active, return scheduled ETA
        result = scheduled_eta_to_stop(bus_id, route_id, stop_order)
        college_eta = scheduled_eta_to_college(bus_id, route_id)
        
        return jsonify({
            "success": True,
            "eta_to_stop": result,
            "eta_to_college": college_eta,
            "is_scheduled": True,
            "message": "Bus not active yet. Showing scheduled ETA."
        })

    result = eta_to_stop(loc["latitude"], loc["longitude"], bus_id, stop_order, route_id)
    college_eta = eta_to_college(loc["latitude"], loc["longitude"], bus_id, route_id)

    return jsonify({
        "success":      True,
        "eta_to_stop":  result,
        "eta_to_college": college_eta,
        "is_scheduled": False
    })


# ── GET /api/student/trip_status ──────────────────────────────────────────────
@student_bp.route("/trip_status", methods=["GET"])
def trip_status():
    bus_id = request.args.get("bus_id", type=int)
    if not bus_id:
        return jsonify({"success": False, "error": "bus_id required"}), 400

    trip = get_active_trip(bus_id)
    bus  = get_bus_by_id(bus_id)
    loc  = get_latest_location(bus_id)

    if not trip:
        return jsonify({
            "success":          True,
            "active":           False,
            "status":           "not_started",
            "bus":              bus,
            "emergency_status": bus.get("emergency_status", 0) if bus else 0,
        })

    return jsonify({
        "success":           True,
        "active":            True,
        "status":            "en_route",
        "trip_id":           trip["id"],
        "passenger_count":   trip["passenger_count"],
        "direction":         trip["direction"],
        "start_time":        trip["start_time"],
        "last_location":     loc,
        "bus":               bus,
        "emergency_status":  bus.get("emergency_status", 0) if bus else 0,
    })


# ── GET /api/student/route_stops ──────────────────────────────────────────────
@student_bp.route("/route_stops", methods=["GET"])
def route_stops():
    route_id = request.args.get("route_id", type=int)
    bus_id   = request.args.get("bus_id", type=int)

    if route_id:
        stops = get_stops_for_route(route_id)
    elif bus_id:
        route = get_route_by_bus(bus_id)
        stops = get_stops_for_route(route["id"]) if route else []
    else:
        return jsonify({"success": False, "error": "route_id or bus_id required"}), 400

    return jsonify({"success": True, "stops": stops})
