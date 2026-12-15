"""
services/eta_service.py — ETA calculation using Haversine + historical averages.

Morning (inbound):  bus current position → student stop → college
Evening (outbound): college → student stop
"""

from datetime import datetime
from database import get_db, fetchall
from services.location_service import haversine
from models.route import get_stops_for_route


# Average bus speed assumption when no history is available
FALLBACK_SPEED_KMH = 30.0


def scheduled_eta_to_stop(bus_id: int, route_id: int, target_stop_order: int) -> dict:
    """Calculate scheduled ETA (minutes) from the first stop to a specific stop."""
    day_of_week = datetime.now().weekday()
    with get_db() as db:
        speed_kmh = _avg_speed_from_history(bus_id, day_of_week, db)
        stops = [dict(r) for r in fetchall(db, """
            SELECT * FROM route_stops WHERE route_id = ?
            ORDER BY stop_order ASC
        """, (route_id,))]

    if not stops:
        return {"eta_minutes": None, "error": "No stops found"}

    relevant = [s for s in stops if 1 <= s["stop_order"] <= target_stop_order]
    
    if not relevant:
        return {"eta_minutes": None, "error": "Stop not found"}

    total_km = 0.0
    for i in range(len(relevant) - 1):
        s1, s2 = relevant[i], relevant[i + 1]
        total_km += haversine(s1["latitude"], s1["longitude"],
                              s2["latitude"], s2["longitude"]) / 1000.0

    eta_min = (total_km / speed_kmh) * 60.0
    return {
        "eta_minutes": round(eta_min, 1),
        "distance_km": round(total_km, 2),
        "is_scheduled": True
    }


def scheduled_eta_to_college(bus_id: int, route_id: int) -> dict:
    """Scheduled ETA from first stop to last stop."""
    with get_db() as db:
        last_stop = fetchall(db, """
            SELECT stop_order FROM route_stops
            WHERE route_id = ? ORDER BY stop_order DESC LIMIT 1
        """, (route_id,))
    if not last_stop:
        return {"eta_minutes": None}
    return scheduled_eta_to_stop(bus_id, route_id, last_stop[0]["stop_order"])
FALLBACK_SPEED_KMH = 30.0


def _avg_speed_from_history(bus_id: int, day_of_week: int, db) -> float:
    """Estimate average speed (km/h) from historical trip durations."""
    rows = fetchall(db, """
        SELECT duration_minutes FROM travel_history
        WHERE bus_id = ? AND day_of_week = ? AND direction = 'inbound'
        ORDER BY trip_date DESC LIMIT 10
    """, (bus_id, day_of_week))

    if not rows:
        return FALLBACK_SPEED_KMH

    # Get total route distance (sum of straight-line legs)
    route_stops = fetchall(db, """
        SELECT latitude, longitude FROM route_stops
        WHERE route_id = (SELECT id FROM routes WHERE bus_id = ?)
        ORDER BY stop_order ASC
    """, (bus_id,))

    if len(route_stops) < 2:
        return FALLBACK_SPEED_KMH

    total_dist_km = 0.0
    for i in range(len(route_stops) - 1):
        r1, r2 = route_stops[i], route_stops[i + 1]
        total_dist_km += haversine(r1["latitude"], r1["longitude"],
                                   r2["latitude"], r2["longitude"]) / 1000.0

    if total_dist_km == 0:
        return FALLBACK_SPEED_KMH

    avg_dur = sum(r["duration_minutes"] for r in rows) / len(rows)
    speed = (total_dist_km / (avg_dur / 60.0))
    return max(10.0, min(speed, 80.0))  # clamp to realistic range


def eta_to_stop(bus_lat: float, bus_lon: float, bus_id: int,
                target_stop_order: int, route_id: int) -> dict:
    """
    Calculate ETA (minutes) from bus current position to a specific stop,
    traversing the ordered stops in sequence (not straight line to stop).
    """
    day_of_week = datetime.now().weekday()

    with get_db() as db:
        speed_kmh = _avg_speed_from_history(bus_id, day_of_week, db)
        stops = [dict(r) for r in fetchall(db, """
            SELECT * FROM route_stops WHERE route_id = ?
            ORDER BY stop_order ASC
        """, (route_id,))]

    if not stops:
        return {"eta_minutes": None, "error": "No stops found"}

    # Find nearest stop order
    from services.location_service import nearest_stop
    result = nearest_stop(bus_lat, bus_lon, stops)
    current_stop = result["stop"]
    dist_to_current_m = result["distance_m"]

    if current_stop is None:
        return {"eta_minutes": None, "error": "Cannot determine bus position"}

    current_order = current_stop["stop_order"]

    if current_order > target_stop_order:
        return {"eta_minutes": 0, "already_passed": True}

    # Leg 1: bus → current stop
    total_km = dist_to_current_m / 1000.0

    # Leg 2: current stop → target stop via intermediate stops
    relevant = [s for s in stops
                if current_order <= s["stop_order"] <= target_stop_order]
    for i in range(len(relevant) - 1):
        s1, s2 = relevant[i], relevant[i + 1]
        total_km += haversine(s1["latitude"], s1["longitude"],
                              s2["latitude"], s2["longitude"]) / 1000.0

    eta_min = (total_km / speed_kmh) * 60.0
    return {
        "eta_minutes":   round(eta_min, 1),
        "speed_kmh":     round(speed_kmh, 1),
        "distance_km":   round(total_km, 2),
        "already_passed": False,
    }


def eta_to_college(bus_lat: float, bus_lon: float, bus_id: int, route_id: int) -> dict:
    """ETA from bus current position to college (last stop)."""
    with get_db() as db:
        last_stop = fetchall(db, """
            SELECT stop_order FROM route_stops
            WHERE route_id = ? ORDER BY stop_order DESC LIMIT 1
        """, (route_id,))
    if not last_stop:
        return {"eta_minutes": None}
    return eta_to_stop(bus_lat, bus_lon, bus_id, last_stop[0]["stop_order"], route_id)
