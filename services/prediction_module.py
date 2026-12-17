"""
services/prediction_module.py — Weekly analytics job.
Reads last 7 days of travel_history per route, computes predictions,
and stores them in the predictions table.
"""

import schedule
import threading
import time
from datetime import datetime, timezone
from database import get_db, fetchall


def run_predictions():
    """Compute weekly predictions for all routes and store results."""
    now_utc = datetime.now(timezone.utc).isoformat()
    print(f"[Prediction] Running prediction job at {now_utc}")

    with get_db() as db:
        routes = fetchall(db, "SELECT id FROM routes")

        for route in routes:
            route_id = route["id"]

            for dow in range(7):
                rows = fetchall(db, """
                    SELECT duration_minutes, peak_passenger_count
                    FROM travel_history
                    WHERE route_id = ? AND day_of_week = ?
                    ORDER BY trip_date DESC LIMIT 7
                """, (route_id, dow))

                if not rows:
                    continue

                avg_dur = sum(r["duration_minutes"] for r in rows) / len(rows)
                avg_pax = sum(r["peak_passenger_count"] for r in rows) / len(rows)

                # High-demand stop: which stop had the most boarding events recently
                high_demand = fetchall(db, """
                    SELECT pe.stop_id, COUNT(*) as cnt
                    FROM passenger_events pe
                    JOIN trips t ON t.id = pe.trip_id
                    WHERE t.bus_id = (SELECT bus_id FROM routes WHERE id = ?)
                      AND pe.event_type = 'board'
                    GROUP BY pe.stop_id
                    ORDER BY cnt DESC LIMIT 1
                """, (route_id,))
                hd_stop = high_demand[0]["stop_id"] if high_demand else None

                # Upsert
                existing = fetchall(db, """
                    SELECT id FROM predictions
                    WHERE route_id = ? AND day_of_week = ?
                """, (route_id, dow))
                if existing:
                    db.execute("""
                        UPDATE predictions
                        SET predicted_duration_min = ?, avg_passenger_count = ?,
                            high_demand_stop_id = ?, generated_at = ?
                        WHERE route_id = ? AND day_of_week = ?
                    """, (round(avg_dur, 1), round(avg_pax, 1), hd_stop, now_utc, route_id, dow))
                else:
                    db.execute("""
                        INSERT INTO predictions
                          (route_id, day_of_week, predicted_duration_min,
                           high_demand_stop_id, avg_passenger_count, generated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (route_id, dow, round(avg_dur, 1), hd_stop, round(avg_pax, 1), now_utc))

    print("[Prediction] Done.")


def start_prediction_scheduler():
    """Run the prediction job every Sunday at 23:00 (local time)."""
    schedule.every().sunday.at("23:00").do(run_predictions)

    def _runner():
        while True:
            schedule.run_pending()
            time.sleep(60)

    t = threading.Thread(target=_runner, daemon=True)
    t.start()
    print("[Prediction] Scheduler started (runs Sundays at 23:00)")
