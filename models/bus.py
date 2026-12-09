"""models/bus.py — Bus and location model operations."""

from database import get_db, fetchone, fetchall


def get_all_buses(conn=None) -> list:
    def _run(db):
        return fetchall(db, "SELECT * FROM buses")
    if conn:
        return _run(conn)
    with get_db() as db:
        return [dict(r) for r in _run(db)]


def get_bus_by_id(bus_id: int, conn=None) -> "Optional[dict]":
    def _run(db):
        row = fetchone(db, "SELECT * FROM buses WHERE id = ?", (bus_id,))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def set_bus_status(bus_id: int, status: str, conn=None):
    def _run(db):
        db.execute("UPDATE buses SET status = ? WHERE id = ?", (status, bus_id))
    if conn:
        return _run(conn)
    with get_db() as db:
        _run(db)


def get_latest_location(bus_id: int, conn=None) -> "Optional[dict]":
    sql = """
        SELECT * FROM bus_locations
        WHERE bus_id = ?
        ORDER BY timestamp DESC
        LIMIT 1
    """
    def _run(db):
        row = fetchone(db, sql, (bus_id,))
        return dict(row) if row else None
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)


def insert_location(bus_id: int, lat: float, lon: float, speed: float, timestamp: str, conn=None):
    sql = """
        INSERT INTO bus_locations (bus_id, latitude, longitude, speed_kmh, timestamp)
        VALUES (?, ?, ?, ?, ?)
    """
    def _run(db):
        db.execute(sql, (bus_id, lat, lon, speed, timestamp))
    if conn:
        return _run(conn)
    with get_db() as db:
        _run(db)


def get_all_bus_statuses(conn=None) -> list:
    sql = """
        SELECT b.id, b.bus_number, b.status,
               bl.latitude, bl.longitude, bl.timestamp as last_seen
        FROM buses b
        LEFT JOIN (
            SELECT bus_id, latitude, longitude, timestamp
            FROM bus_locations
            WHERE id IN (
                SELECT MAX(id) FROM bus_locations GROUP BY bus_id
            )
        ) bl ON bl.bus_id = b.id
    """
    def _run(db):
        return [dict(r) for r in fetchall(db, sql)]
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)
