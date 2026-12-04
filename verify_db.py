import sqlite3
import os

DB_PATH = "c:\\Users\\VICTUS\\Desktop\\ShuttleSync\\bus_tracking_system\\database.db"

def verify():
    if not os.path.exists(DB_PATH):
        print(f"Error: {DB_PATH} not found.")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    print("Checking 'stop_order' data types:")
    rows = cur.execute("SELECT typeof(stop_order), stop_order FROM route_stops LIMIT 10").fetchall()
    for row in rows:
        print(f"  Type: {row[0]}, Value: {row[1]}")

    print("\nChecking for duplicates in route 1:")
    rows = cur.execute("SELECT stop_name, COUNT(*) FROM route_stops WHERE route_id = 1 GROUP BY stop_name HAVING COUNT(*) > 1").fetchall()
    if rows:
        print("  Found duplicates in route_stops table (this shouldn't happen with the current seed logic):")
        for row in rows:
            print(f"    {row[0]}: {row[1]} times")
    else:
        print("  No duplicates found in route_stops table.")

    conn.close()

if __name__ == "__main__":
    verify()
