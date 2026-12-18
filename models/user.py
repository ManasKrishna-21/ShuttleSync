"""models/user.py — Driver and Student model operations."""

import hashlib
from database import get_db, fetchone, fetchall


def _hash(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


# ── Drivers ───────────────────────────────────────────────────────────────────

def authenticate_driver(driver_code: str, password: str, conn=None) -> "Optional[dict]":
    sql = """
        SELECT d.*, b.bus_number, b.status as bus_status,
               r.route_name, r.id as route_id
        FROM drivers d
        JOIN buses b   ON b.id = d.bus_id
        JOIN routes r  ON r.bus_id = d.bus_id
        WHERE d.driver_code = ? AND d.password_hash = ?
    """
    def _run(db):
        row = fetchone(db, sql, (driver_code, _hash(password)))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def get_driver_by_code(driver_code: str, conn=None) -> "Optional[dict]":
    def _run(db):
        row = fetchone(db, "SELECT * FROM drivers WHERE driver_code = ?", (driver_code,))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


# ── Students ──────────────────────────────────────────────────────────────────

def authenticate_student(student_code: str, password: str, conn=None) -> "Optional[dict]":
    sql = """
        SELECT s.*, b.bus_number,
               rs.stop_name, rs.latitude as stop_lat, rs.longitude as stop_lon,
               rs.stop_order,
               r.route_name, r.id as route_id
        FROM students s
        JOIN buses b        ON b.id  = s.bus_id
        JOIN route_stops rs ON rs.id = s.stop_id
        JOIN routes r       ON r.id  = rs.route_id
        WHERE s.student_code = ? AND s.password_hash = ?
    """
    def _run(db):
        row = fetchone(db, sql, (student_code, _hash(password)))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def get_students_for_bus(bus_id: int, conn=None) -> list:
    sql = """
        SELECT s.*, rs.stop_name, rs.stop_order, rs.latitude as stop_lat, rs.longitude as stop_lon
        FROM students s
        JOIN route_stops rs ON rs.id = s.stop_id
        WHERE s.bus_id = ?
        ORDER BY rs.stop_order ASC, s.full_name ASC
    """
    def _run(db):
        return [dict(r) for r in fetchall(db, sql, (bus_id,))]
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)
