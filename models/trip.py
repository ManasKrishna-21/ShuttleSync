"""models/trip.py — Trip lifecycle model operations."""

from database import get_db, fetchone, fetchall


def create_trip(bus_id: int, driver_id: int, start_time: str, direction: str = "inbound", conn=None) -> int:
    sql = """
        INSERT INTO trips (bus_id, driver_id, start_time, status, direction)
        VALUES (?, ?, ?, 'active', ?)
    """
    def _run(db):
        cur = db.execute(sql, (bus_id, driver_id, start_time, direction))
        return cur.lastrowid
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def get_active_trip(bus_id: int, conn=None) -> "Optional[dict]":
    sql = "SELECT * FROM trips WHERE bus_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1"
    def _run(db):
        row = fetchone(db, sql, (bus_id,))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def end_trip(trip_id: int, end_time: str, passenger_count: int, conn=None):
    sql = """
        UPDATE trips
        SET status = 'completed', end_time = ?, passenger_count = ?
        WHERE id = ?
    """
    def _run(db):
        db.execute(sql, (end_time, passenger_count, trip_id))
    if conn:
        return _run(conn)
    with get_db() as db:
        _run(db)


def update_passenger_count(trip_id: int, delta: int, conn=None):
    def _run(db):
        db.execute("UPDATE trips SET passenger_count = passenger_count + ? WHERE id = ?",
                   (delta, trip_id))
    if conn:
        return _run(conn)
    with get_db() as db:
        _run(db)


def log_passenger_event(trip_id: int, student_id: int, event_type: str, stop_id: int,
                        timestamp: str, conn=None):
    sql = """
        INSERT INTO passenger_events (trip_id, student_id, event_type, stop_id, timestamp)
        VALUES (?, ?, ?, ?, ?)
    """
    def _run(db):
        db.execute(sql, (trip_id, student_id, event_type, stop_id, timestamp))
    if conn:
        return _run(conn)
    with get_db() as db:
        _run(db)


def get_recent_trips(bus_id: int, limit: int = 10, conn=None) -> list:
    sql = """
        SELECT * FROM trips WHERE bus_id = ?
        ORDER BY id DESC LIMIT ?
    """
    def _run(db):
        return [dict(r) for r in fetchall(db, sql, (bus_id, limit))]
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)
