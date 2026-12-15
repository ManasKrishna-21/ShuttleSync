"""
services/history_tracker.py — Writes completed trip records to travel_history.
"""

from datetime import datetime
from database import get_db, fetchone


def record_completed_trip(trip_id: int):
    """
    Called when a driver ends a route. Reads the trip record and writes
    a summarised row to travel_history for analytics and ETA predictions.
    """
    with get_db() as db:
        trip = fetchone(db, "SELECT * FROM trips WHERE id = ?", (trip_id,))
        if not trip:
            return

        trip = dict(trip)
        if trip["status"] != "completed" or not trip["end_time"]:
            return

        # Check if already recorded
        existing = fetchone(db, "SELECT id FROM travel_history WHERE trip_id = ?", (trip_id,))
        if existing:
            return

        route = fetchone(db, "SELECT id FROM routes WHERE bus_id = ?", (trip["bus_id"],))
        if not route:
            return

        start_dt = datetime.fromisoformat(trip["start_time"])
        end_dt   = datetime.fromisoformat(trip["end_time"])
        duration = (end_dt - start_dt).total_seconds() / 60.0

        db.execute("""
            INSERT INTO travel_history
              (trip_id, bus_id, route_id, trip_date, day_of_week,
               start_time, end_time, duration_minutes, peak_passenger_count, direction)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            trip_id,
            trip["bus_id"],
            route["id"],
            start_dt.date().isoformat(),
            start_dt.weekday(),
            trip["start_time"],
            trip["end_time"],
            round(duration, 2),
            trip["passenger_count"] or 0,
            trip["direction"],
        ))
