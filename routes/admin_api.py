"""
routes/admin_api.py — Admin analytics API blueprint.
No authentication required (LAN-internal use).
"""

from flask import Blueprint, jsonify, request
from models.bus import get_all_bus_statuses
from database import get_db, fetchall, fetchone
from services.sos_service import get_active_alerts, resolve_alert

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


# ── GET /api/admin/all_buses ──────────────────────────────────────────────────
@admin_bp.route("/all_buses", methods=["GET"])
def all_buses():
    buses = get_all_bus_statuses()
    return jsonify({"success": True, "buses": buses})


# ── GET /api/admin/route_stats ────────────────────────────────────────────────
@admin_bp.route("/route_stats", methods=["GET"])
def route_stats():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT r.route_name, r.region,
                   COUNT(s.id) as student_count,
                   b.bus_number, b.status
            FROM routes r
            JOIN buses b     ON b.id = r.bus_id
            LEFT JOIN students s ON s.bus_id = b.id
            GROUP BY r.id
        """)
    return jsonify({"success": True, "routes": [dict(r) for r in rows]})


# ── GET /api/admin/passenger_history ─────────────────────────────────────────
@admin_bp.route("/passenger_history", methods=["GET"])
def passenger_history():
    days = request.args.get("days", 30, type=int)
    with get_db() as db:
        rows = fetchall(db, """
            SELECT b.bus_number, th.trip_date, th.duration_minutes,
                   th.peak_passenger_count, th.direction
            FROM travel_history th
            JOIN buses b ON b.id = th.bus_id
            WHERE th.trip_date >= date('now', ? || ' days')
            ORDER BY th.trip_date DESC, b.bus_number
        """, (f"-{days}",))
    return jsonify({"success": True, "history": [dict(r) for r in rows]})


# ── GET /api/admin/stop_load ──────────────────────────────────────────────────
@admin_bp.route("/stop_load", methods=["GET"])
def stop_load():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT rs.stop_name, COUNT(s.id) as student_count,
                   r.route_name
            FROM route_stops rs
            JOIN routes r ON r.id = rs.route_id
            LEFT JOIN students s ON s.stop_id = rs.id
            WHERE rs.stop_order < 10
            GROUP BY rs.id
            ORDER BY student_count DESC
        """)
    return jsonify({"success": True, "stops": [dict(r) for r in rows]})


# ── GET /api/admin/weekly_summary ─────────────────────────────────────────────
@admin_bp.route("/weekly_summary", methods=["GET"])
def weekly_summary():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT b.bus_number, r.route_name,
                   COUNT(th.id) as trips_in_period,
                   ROUND(AVG(th.duration_minutes), 1) as avg_duration_min,
                   ROUND(AVG(th.peak_passenger_count), 1) as avg_passengers
            FROM travel_history th
            JOIN buses b  ON b.id  = th.bus_id
            JOIN routes r ON r.id  = th.route_id
            WHERE th.trip_date >= date('now', '-30 days')
            GROUP BY th.bus_id
            ORDER BY b.bus_number
        """)
    return jsonify({"success": True, "summary": [dict(r) for r in rows]})


# ── GET /api/admin/alert_history ────────────────────────────────────────────────
@admin_bp.route("/alert_history", methods=["GET"])
def alert_history():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT a.id, a.bus_id, b.bus_number, a.alert_type,
                   a.timestamp, a.is_resolved as resolved, a.confidence
            FROM emergency_alerts a
            JOIN buses b ON b.id = a.bus_id
            ORDER BY a.timestamp DESC
            LIMIT 100
        """)
    return jsonify({"success": True, "history": [dict(r) for r in rows]})


# ── GET /api/admin/all_routes_stops ──────────────────────────────────────────
@admin_bp.route("/all_routes_stops", methods=["GET"])
def all_routes_stops():
    """Return all routes with their stops (lat/lon) ordered for map drawing."""
    with get_db() as db:
        route_rows = fetchall(db, "SELECT id, route_name FROM routes ORDER BY id")
        result = []
        for route in route_rows:
            stops = fetchall(db, """
                SELECT stop_name, latitude, longitude, stop_order
                FROM route_stops
                WHERE route_id = ?
                ORDER BY stop_order ASC
            """, (route["id"],))
            result.append({
                "route_id":   route["id"],
                "route_name": route["route_name"],
                "stops": [dict(s) for s in stops],
            })
    return jsonify({"success": True, "routes": result})


# ── GET /api/admin/bus_status ────────────────────────────────────────────────
@admin_bp.route("/bus_status", methods=["GET"])
def bus_status():
    """Returns all bus statuses including emergency_status flag."""
    with get_db() as db:
        rows = fetchall(db, """
            SELECT b.id, b.bus_number, b.status, b.emergency_status,
                   bl.latitude, bl.longitude, bl.timestamp as last_seen
            FROM buses b
            LEFT JOIN (
                SELECT bus_id, latitude, longitude, timestamp
                FROM bus_locations
                WHERE id IN (
                    SELECT MAX(id) FROM bus_locations GROUP BY bus_id
                )
            ) bl ON bl.bus_id = b.id
        """)
    return jsonify({"success": True, "buses": [dict(r) for r in rows]})


# ── GET /api/admin/emergency_alerts ────────────────────────────────────────────
@admin_bp.route("/emergency_alerts", methods=["GET"])
def emergency_alerts():
    """Return all unresolved emergency alerts."""
    alerts = get_active_alerts()
    return jsonify({"success": True, "alerts": alerts})


# ── POST /api/admin/resolve_alert ──────────────────────────────────────────────
@admin_bp.route("/resolve_alert", methods=["POST"])
def resolve_emergency_alert():
    """Mark an emergency alert as resolved and clear bus emergency_status."""
    data     = request.get_json(force=True) or {}
    alert_id = data.get("alert_id")
    if not alert_id:
        return jsonify({"success": False, "error": "alert_id required"}), 400
    ok = resolve_alert(int(alert_id))
    if not ok:
        return jsonify({"success": False, "error": "Alert not found"}), 404
    return jsonify({"success": True, "message": f"Alert #{alert_id} resolved"})


# ═══════════════════════════════════════════════════════════════════════════════
# FLEET POPULATION — Students, Drivers, Routes CRUD
# ═══════════════════════════════════════════════════════════════════════════════

import hashlib as _hashlib

def _hash(pw: str) -> str:
    return _hashlib.sha256(pw.encode()).hexdigest()


# ── GET /api/admin/fp/students ────────────────────────────────────────────────
@admin_bp.route("/fp/students", methods=["GET"])
def fp_list_students():
    """Return all students with bus and stop info."""
    with get_db() as db:
        rows = fetchall(db, """
            SELECT s.id, s.full_name, s.student_code, s.bus_id, s.stop_id,
                   b.bus_number,
                   rs.stop_name,
                   r.route_name, r.region
            FROM students s
            LEFT JOIN buses       b  ON b.id  = s.bus_id
            LEFT JOIN route_stops rs ON rs.id = s.stop_id
            LEFT JOIN routes      r  ON r.bus_id = s.bus_id
            ORDER BY s.full_name ASC
        """)
    return jsonify({"success": True, "students": [dict(r) for r in rows]})


# ── POST /api/admin/fp/students ───────────────────────────────────────────────
@admin_bp.route("/fp/students", methods=["POST"])
def fp_create_student():
    """Create a new student record."""
    d = request.get_json(force=True) or {}
    name = (d.get("full_name") or "").strip()
    code = (d.get("student_code") or "").strip()
    pw   = (d.get("password") or "").strip()
    bus_id  = d.get("bus_id")
    stop_id = d.get("stop_id")
    if not (name and code and pw and bus_id and stop_id):
        return jsonify({"success": False, "error": "All fields required"}), 400
    with get_db() as db:
        existing = fetchone(db, "SELECT id FROM students WHERE student_code = ?", (code,))
        if existing:
            return jsonify({"success": False, "error": "Student code already exists"}), 409
        db.execute(
            "INSERT INTO students (full_name, student_code, password_hash, bus_id, stop_id) VALUES (?,?,?,?,?)",
            (name, code, _hash(pw), int(bus_id), int(stop_id))
        )
    return jsonify({"success": True, "message": f"Student '{name}' created"}), 201


# ── PUT /api/admin/fp/students/<id> ──────────────────────────────────────────
@admin_bp.route("/fp/students/<int:sid>", methods=["PUT"])
def fp_update_student(sid: int):
    """Update an existing student."""
    d = request.get_json(force=True) or {}
    with get_db() as db:
        row = fetchone(db, "SELECT id FROM students WHERE id = ?", (sid,))
        if not row:
            return jsonify({"success": False, "error": "Student not found"}), 404
        fields, vals = [], []
        if "full_name" in d and d["full_name"].strip():
            fields.append("full_name = ?"); vals.append(d["full_name"].strip())
        if "student_code" in d and d["student_code"].strip():
            fields.append("student_code = ?"); vals.append(d["student_code"].strip())
        if "password" in d and d["password"].strip():
            fields.append("password_hash = ?"); vals.append(_hash(d["password"].strip()))
        if "bus_id" in d and d["bus_id"]:
            fields.append("bus_id = ?"); vals.append(int(d["bus_id"]))
        if "stop_id" in d and d["stop_id"]:
            fields.append("stop_id = ?"); vals.append(int(d["stop_id"]))
        if not fields:
            return jsonify({"success": False, "error": "No fields to update"}), 400
        vals.append(sid)
        db.execute(f"UPDATE students SET {', '.join(fields)} WHERE id = ?", vals)
    return jsonify({"success": True, "message": f"Student #{sid} updated"})


# ── DELETE /api/admin/fp/students/<id> ───────────────────────────────────────
@admin_bp.route("/fp/students/<int:sid>", methods=["DELETE"])
def fp_delete_student(sid: int):
    with get_db() as db:
        row = fetchone(db, "SELECT full_name FROM students WHERE id = ?", (sid,))
        if not row:
            return jsonify({"success": False, "error": "Student not found"}), 404
        db.execute("DELETE FROM students WHERE id = ?", (sid,))
    return jsonify({"success": True, "message": f"Student '{row['full_name']}' deleted"})


# ── GET /api/admin/fp/drivers ─────────────────────────────────────────────────
@admin_bp.route("/fp/drivers", methods=["GET"])
def fp_list_drivers():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT d.id, d.full_name, d.driver_code, d.phone, d.bus_id,
                   b.bus_number, b.status as bus_status,
                   r.route_name
            FROM drivers d
            LEFT JOIN buses  b ON b.id = d.bus_id
            LEFT JOIN routes r ON r.bus_id = d.bus_id
            ORDER BY d.full_name ASC
        """)
    return jsonify({"success": True, "drivers": [dict(r) for r in rows]})


# ── POST /api/admin/fp/drivers ────────────────────────────────────────────────
@admin_bp.route("/fp/drivers", methods=["POST"])
def fp_create_driver():
    d = request.get_json(force=True) or {}
    name  = (d.get("full_name") or "").strip()
    code  = (d.get("driver_code") or "").strip()
    pw    = (d.get("password") or "").strip()
    bus_id = d.get("bus_id")
    phone  = (d.get("phone") or "").strip()
    if not (name and code and pw and bus_id):
        return jsonify({"success": False, "error": "Name, code, password and bus are required"}), 400
    with get_db() as db:
        existing = fetchone(db, "SELECT id FROM drivers WHERE driver_code = ?", (code,))
        if existing:
            return jsonify({"success": False, "error": "Driver code already exists"}), 409
        db.execute(
            "INSERT INTO drivers (full_name, driver_code, password_hash, bus_id, phone) VALUES (?,?,?,?,?)",
            (name, code, _hash(pw), int(bus_id), phone or None)
        )
    return jsonify({"success": True, "message": f"Driver '{name}' created"}), 201


# ── PUT /api/admin/fp/drivers/<id> ───────────────────────────────────────────
@admin_bp.route("/fp/drivers/<int:did>", methods=["PUT"])
def fp_update_driver(did: int):
    d = request.get_json(force=True) or {}
    with get_db() as db:
        row = fetchone(db, "SELECT id FROM drivers WHERE id = ?", (did,))
        if not row:
            return jsonify({"success": False, "error": "Driver not found"}), 404
        fields, vals = [], []
        if "full_name" in d and d["full_name"].strip():
            fields.append("full_name = ?"); vals.append(d["full_name"].strip())
        if "driver_code" in d and d["driver_code"].strip():
            fields.append("driver_code = ?"); vals.append(d["driver_code"].strip())
        if "password" in d and d["password"].strip():
            fields.append("password_hash = ?"); vals.append(_hash(d["password"].strip()))
        if "bus_id" in d and d["bus_id"]:
            fields.append("bus_id = ?"); vals.append(int(d["bus_id"]))
        if "phone" in d:
            fields.append("phone = ?"); vals.append(d["phone"] or None)
        if not fields:
            return jsonify({"success": False, "error": "No fields to update"}), 400
        vals.append(did)
        db.execute(f"UPDATE drivers SET {', '.join(fields)} WHERE id = ?", vals)
    return jsonify({"success": True, "message": f"Driver #{did} updated"})


# ── DELETE /api/admin/fp/drivers/<id> ────────────────────────────────────────
@admin_bp.route("/fp/drivers/<int:did>", methods=["DELETE"])
def fp_delete_driver(did: int):
    with get_db() as db:
        row = fetchone(db, "SELECT full_name FROM drivers WHERE id = ?", (did,))
        if not row:
            return jsonify({"success": False, "error": "Driver not found"}), 404
        db.execute("DELETE FROM drivers WHERE id = ?", (did,))
    return jsonify({"success": True, "message": f"Driver '{row['full_name']}' deleted"})


# ── GET /api/admin/fp/routes ──────────────────────────────────────────────────
@admin_bp.route("/fp/routes", methods=["GET"])
def fp_list_routes():
    with get_db() as db:
        rows = fetchall(db, """
            SELECT r.id, r.route_name, r.region, r.bus_id,
                   b.bus_number,
                   COUNT(DISTINCT rs.id) as stop_count,
                   COUNT(DISTINCT s.id)  as student_count
            FROM routes r
            LEFT JOIN buses       b  ON b.id = r.bus_id
            LEFT JOIN route_stops rs ON rs.route_id = r.id
            LEFT JOIN students    s  ON s.bus_id = r.bus_id
            GROUP BY r.id
            ORDER BY r.id ASC
        """)
    return jsonify({"success": True, "routes": [dict(r) for r in rows]})


# ── POST /api/admin/fp/routes ─────────────────────────────────────────────────
@admin_bp.route("/fp/routes", methods=["POST"])
def fp_create_route():
    """Create a new route with its stops."""
    d = request.get_json(force=True) or {}
    name   = (d.get("route_name") or "").strip()
    region = (d.get("region") or "").strip()
    bus_id = d.get("bus_id")
    new_bus_number = (d.get("new_bus_number") or "").strip()
    stops  = d.get("stops") or []   # [{stop_name, latitude, longitude}]

    if not name:
        return jsonify({"success": False, "error": "Route name is required"}), 400

    with get_db() as db:
        # If new bus number specified or bus_id == "new"
        if new_bus_number or str(bus_id).lower() == "new":
            if not new_bus_number:
                # auto-generate next bus number
                max_bus = fetchone(db, "SELECT MAX(id) as max_id FROM buses")
                next_num = (max_bus["max_id"] or 0) + 1
                new_bus_number = f"Bus-{next_num:02d}"
            
            existing_bus = fetchone(db, "SELECT id FROM buses WHERE bus_number = ?", (new_bus_number,))
            if existing_bus:
                target_bus_id = existing_bus["id"]
            else:
                cur = db.execute("INSERT INTO buses (bus_number, capacity, status) VALUES (?, 50, 'active')", (new_bus_number,))
                target_bus_id = cur.lastrowid
        else:
            if not bus_id:
                return jsonify({"success": False, "error": "Please assign a bus or provide a new bus number"}), 400
            target_bus_id = int(bus_id)

        # Check if target bus already has a route
        existing_route = fetchone(db, "SELECT id, route_name FROM routes WHERE bus_id = ?", (target_bus_id,))
        if existing_route:
            return jsonify({
                "success": False,
                "error": f"Selected bus is already assigned to route '{existing_route['route_name']}'. Please select or create a new bus."
            }), 409

        total_stops = max(1, len(stops))
        cur = db.execute(
            "INSERT INTO routes (route_name, region, bus_id, total_stops) VALUES (?,?,?,?)",
            (name, region or "Palakkad", target_bus_id, total_stops)
        )
        route_id = cur.lastrowid

        # Insert stops if provided
        for idx, stop in enumerate(stops, start=1):
            sname = (stop.get("stop_name") or f"Stop {idx}").strip()
            try:
                lat = float(stop.get("latitude") or 10.7441)
            except (ValueError, TypeError):
                lat = 10.7441
            try:
                lon = float(stop.get("longitude") or 76.4340)
            except (ValueError, TypeError):
                lon = 76.4340
            db.execute(
                "INSERT INTO route_stops (route_id, stop_name, latitude, longitude, stop_order) VALUES (?,?,?,?,?)",
                (route_id, sname, lat, lon, idx)
            )

    return jsonify({"success": True, "message": f"Route '{name}' created successfully", "route_id": route_id}), 201


# ── DELETE /api/admin/fp/routes/<id> ─────────────────────────────────────────
@admin_bp.route("/fp/routes/<int:rid>", methods=["DELETE"])
def fp_delete_route(rid: int):
    with get_db() as db:
        row = fetchone(db, "SELECT route_name FROM routes WHERE id = ?", (rid,))
        if not row:
            return jsonify({"success": False, "error": "Route not found"}), 404
        db.execute("DELETE FROM route_stops WHERE route_id = ?", (rid,))
        db.execute("DELETE FROM routes WHERE id = ?", (rid,))
    return jsonify({"success": True, "message": f"Route '{row['route_name']}' deleted"})


# ── GET /api/admin/fp/buses ───────────────────────────────────────────────────
@admin_bp.route("/fp/buses", methods=["GET"])
def fp_list_buses():
    """Return all buses with assignment status for dropdowns."""
    with get_db() as db:
        rows = fetchall(db, """
            SELECT b.id, b.bus_number, b.status, r.route_name
            FROM buses b
            LEFT JOIN routes r ON r.bus_id = b.id
            ORDER BY b.bus_number ASC
        """)
    return jsonify({"success": True, "buses": [dict(r) for r in rows]})


# ── GET /api/admin/fp/stops/<bus_id> ─────────────────────────────────────────
@admin_bp.route("/fp/stops/<int:bus_id>", methods=["GET"])
def fp_stops_for_bus(bus_id: int):
    """Return stops for a bus's route (for student boarding-stop dropdown)."""
    with get_db() as db:
        route = fetchone(db, "SELECT id FROM routes WHERE bus_id = ?", (bus_id,))
        if not route:
            return jsonify({"success": True, "stops": []})
        stops = fetchall(db,
            "SELECT id, stop_name, stop_order FROM route_stops WHERE route_id = ? ORDER BY stop_order ASC",
            (route["id"],))
    return jsonify({"success": True, "stops": [dict(s) for s in stops]})
