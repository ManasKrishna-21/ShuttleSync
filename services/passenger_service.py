"""
services/passenger_service.py — Student board/exit tracking per trip.
"""

from datetime import datetime, timezone
from database import get_db, fetchone
from models.trip import log_passenger_event, update_passenger_count


def board_student(trip_id: int, student_id: int, stop_id: int) -> dict:
    """Log a student boarding. Returns error if student not found or already boarded."""
    ts = datetime.now(timezone.utc).isoformat()
    with get_db() as db:
        student = fetchone(db, "SELECT id, full_name FROM students WHERE id = ?", (student_id,))
        if not student:
            return {"success": False, "error": "Student not found"}

        # Check not already boarded on this trip
        already = fetchone(db, """
            SELECT id FROM passenger_events
            WHERE trip_id = ? AND student_id = ? AND event_type = 'board'
        """, (trip_id, student_id))
        if already:
            return {"success": False, "error": "Student already boarded"}

        log_passenger_event(trip_id, student_id, "board", stop_id, ts, conn=db)
        update_passenger_count(trip_id, 1, conn=db)

    return {"success": True, "student_name": dict(student)["full_name"], "timestamp": ts}


def exit_student(trip_id: int, student_id: int, stop_id: int) -> dict:
    """Log a student exiting."""
    ts = datetime.now(timezone.utc).isoformat()
    with get_db() as db:
        student = fetchone(db, "SELECT id, full_name FROM students WHERE id = ?", (student_id,))
        if not student:
            return {"success": False, "error": "Student not found"}

        log_passenger_event(trip_id, student_id, "exit", stop_id, ts, conn=db)
        update_passenger_count(trip_id, -1, conn=db)

    return {"success": True, "student_name": dict(student)["full_name"], "timestamp": ts}


def get_current_passengers(trip_id: int) -> list:
    """Return list of students currently on the bus (boarded but not exited)."""
    with get_db() as db:
        rows = db.execute("""
            SELECT s.id, s.full_name, rs.stop_name
            FROM passenger_events pe
            JOIN students    s  ON s.id  = pe.student_id
            JOIN route_stops rs ON rs.id = pe.stop_id
            WHERE pe.trip_id = ? AND pe.event_type = 'board'
              AND NOT EXISTS (
                  SELECT 1 FROM passenger_events pe2
                  WHERE pe2.trip_id = pe.trip_id
                    AND pe2.student_id = pe.student_id
                    AND pe2.event_type = 'exit'
              )
        """, (trip_id,)).fetchall()
        return [dict(r) for r in rows]
