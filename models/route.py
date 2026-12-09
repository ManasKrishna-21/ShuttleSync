"""models/route.py — Route and stop model operations."""

from database import get_db, fetchone, fetchall

def get_route_by_bus(bus_id: int, conn=None) -> "Optional[dict]":
    """Retrieves basic route info for a specific bus."""
    sql = "SELECT id, bus_id, route_name, region FROM routes WHERE bus_id = ?"
    def _run(db):
        row = fetchone(db, sql, (bus_id,))
        return dict(row) if row else None
    
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)

def get_stops_for_route(route_id: int, conn=None) -> list:
    """
    Retrieves the ordered sequence of stops for a route.
    Includes the ID which is critical for student-to-stop mapping.
    """
    sql = """
        SELECT id, stop_name, latitude, longitude, stop_order 
        FROM route_stops
        WHERE route_id = ?
        ORDER BY stop_order ASC
    """
    def _run(db):
        # Using dict(r) ensures the API returns JSON objects with keys
        return [dict(r) for r in fetchall(db, sql, (route_id,))]
    
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)

def get_stop_by_id(stop_id: int, conn=None) -> "Optional[dict]":
    """Retrieves specific stop details by its primary key."""
    sql = "SELECT id, route_id, stop_name, latitude, longitude, stop_order FROM route_stops WHERE id = ?"
    def _run(db):
        row = fetchone(db, sql, (stop_id,))
        return dict(row) if row else None
    
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)

def get_all_routes(conn=None) -> list:
    """Retrieves all available routes for the main dashboard."""
    sql = "SELECT id, bus_id, route_name, region FROM routes ORDER BY id ASC"
    def _run(db):
        return [dict(r) for r in fetchall(db, sql)]
    
    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)

def get_route_with_stops(route_id: int, conn=None) -> "Optional[dict]":
    """
    Helper function to get a full route object containing its stops nested.
    Useful for the 'ShuttleSync' student app view.
    """
    def _run(db):
        route_row = fetchone(db, "SELECT * FROM routes WHERE id = ?", (route_id,))
        if not route_row:
            return None
        
        route = dict(route_row)
        route['stops'] = get_stops_for_route(route_id, conn=db)
        return route

    if conn:
        return _run(conn)
    with get_db() as db:
        return _run(db)