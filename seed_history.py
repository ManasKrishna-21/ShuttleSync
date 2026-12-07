import os
import random
from datetime import datetime, timedelta
import sqlite3
from config import DATABASE_PATH

def seed_1_month_history():
    print(f"Connecting to DB: {DATABASE_PATH}")
    if not os.path.exists(DATABASE_PATH):
        print("Database not found. Please run seed.py to create the schema and initial data first.")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    # Get buses and their routes
    cursor.execute("""
        SELECT b.id, b.bus_number, r.id, d.id
        FROM buses b
        JOIN routes r ON r.bus_id = b.id
        JOIN drivers d ON d.bus_id = b.id
    """)
    bus_info = cursor.fetchall()
    if not bus_info:
        print("No buses/routes/drivers found.")
        return

    today_dt = datetime.utcnow()
    # Let's generate data for the past 30 days
    
    trips_to_insert = []
    history_to_insert = []
    alerts_to_insert = []

    # Get next trip_id (just fetch the max and increment safely, or we let SQLite do it and fetch lastrowid)
    # We will insert trips, grab the id, insert travel_history using that id
    
    from database import get_db

    with get_db() as db:
        for i in range(1, 40): # 39 days back
            target_date = today_dt - timedelta(days=i)
            # Skip Sundays (6)
            if target_date.weekday() == 6:
                continue
            
            trip_date_str = target_date.strftime("%Y-%m-%d")
            day_of_week = target_date.weekday()
            
            for b_id, b_num, r_id, d_id in bus_info:
                # 2 trips per day per bus (inbound and outbound)
                for direction in ['inbound', 'outbound']:
                    # Random start time (inbound around 7-8 AM, outbound around 4-5 PM)
                    if direction == 'inbound':
                        h = random.randint(7, 8)
                    else:
                        h = random.randint(16, 17)
                    m = random.randint(0, 59)
                    
                    start_dt = target_date.replace(hour=h, minute=m, second=0, microsecond=0)
                    duration_mins = random.uniform(35, 75)
                    end_dt = start_dt + timedelta(minutes=duration_mins)
                    
                    start_str = start_dt.isoformat() + "Z"
                    end_str = end_dt.isoformat() + "Z"
                    
                    passengers = random.randint(15, 48)
                    
                    # Insert trip
                    cursor = db.cursor()
                    cursor.execute("""
                        INSERT INTO trips (bus_id, driver_id, start_time, end_time, status, passenger_count, direction)
                        VALUES (?, ?, ?, ?, 'completed', ?, ?)
                    """, (b_id, d_id, start_str, end_str, passengers, direction))
                    trip_id = cursor.lastrowid
                    
                    # Insert travel history
                    cursor.execute("""
                        INSERT INTO travel_history (trip_id, bus_id, route_id, trip_date, day_of_week, start_time, end_time, duration_minutes, peak_passenger_count, direction)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (trip_id, b_id, r_id, trip_date_str, day_of_week, start_str, end_str, duration_mins, passengers, direction))
                    
                    # Sometimes insert an alert
                    if random.random() < 0.05: # 5% chance per trip
                        alert_type = random.choice(['crash', 'glass_break', 'scream', 'manual'])
                        alert_time = start_dt + timedelta(minutes=random.uniform(5, duration_mins-5))
                        lat = random.uniform(10.6, 11.0)
                        lon = random.uniform(76.4, 76.8)
                        conf = None if alert_type == 'manual' else random.uniform(0.7, 0.99)
                        
                        # Some alerts resolved, some active
                        resolved = 1 if random.random() < 0.8 else 0
                        cursor.execute("""
                            INSERT INTO emergency_alerts (bus_id, trip_id, latitude, longitude, alert_type, confidence, timestamp, is_resolved)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (b_id, trip_id, lat, lon, alert_type, conf, alert_time.isoformat() + "Z", resolved))
        db.commit()

    print("Seeded history for the past ~40 days.")

if __name__ == "__main__":
    seed_1_month_history()
