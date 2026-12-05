-- ShuttleSync Database Schema
-- SQLite (production-ready to port to MySQL)
-- Run once via: python seed.py  (which calls this file then inserts data)

PRAGMA foreign_keys = ON;

-- ─────────────────────────────────────────────
-- BUSES
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS buses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    bus_number       TEXT    NOT NULL UNIQUE,
    capacity         INTEGER NOT NULL DEFAULT 50,
    status           TEXT    NOT NULL DEFAULT 'inactive', -- 'active' | 'inactive'
    emergency_status INTEGER NOT NULL DEFAULT 0           -- 0 = safe, 1 = emergency
);

-- ─────────────────────────────────────────────
-- ROUTES
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS routes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    bus_id          INTEGER NOT NULL UNIQUE,
    route_name      TEXT    NOT NULL,
    total_stops     INTEGER NOT NULL DEFAULT 10,
    region          TEXT    NOT NULL,
    FOREIGN KEY (bus_id) REFERENCES buses(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────────
-- ROUTE STOPS
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS route_stops (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id    INTEGER NOT NULL,
    stop_name   TEXT    NOT NULL,
    latitude    REAL    NOT NULL,
    longitude   REAL    NOT NULL,
    stop_order  INTEGER NOT NULL,  -- 1 = first pickup, 10 = college (last)
    FOREIGN KEY (route_id) REFERENCES routes(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_route_stops_route_id ON route_stops(route_id);
CREATE INDEX IF NOT EXISTS idx_route_stops_order ON route_stops(route_id, stop_order);

-- ─────────────────────────────────────────────
-- DRIVERS
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS drivers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_code     TEXT    NOT NULL UNIQUE,  -- e.g. D001
    full_name       TEXT    NOT NULL,
    phone           TEXT,
    bus_id          INTEGER NOT NULL UNIQUE,
    password_hash   TEXT    NOT NULL,
    FOREIGN KEY (bus_id) REFERENCES buses(id) ON DELETE RESTRICT
);

-- ─────────────────────────────────────────────
-- STUDENTS
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS students (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code    TEXT    NOT NULL UNIQUE,  -- e.g. S001
    full_name       TEXT    NOT NULL,
    bus_id          INTEGER NOT NULL,
    stop_id         INTEGER NOT NULL,         -- their boarding stop
    password_hash   TEXT    NOT NULL,
    blood_group     TEXT,                     -- e.g. 'A+', 'O-'
    gmail           TEXT,                     -- e.g. 'student@gmail.com'
    phone           TEXT,                     -- 10-digit Indian mobile
    year_of_study   INTEGER,                  -- 1, 2, 3, or 4
    FOREIGN KEY (bus_id)  REFERENCES buses(id)        ON DELETE RESTRICT,
    FOREIGN KEY (stop_id) REFERENCES route_stops(id)  ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_students_bus_id  ON students(bus_id);
CREATE INDEX IF NOT EXISTS idx_students_stop_id ON students(stop_id);

-- ─────────────────────────────────────────────
-- BUS LOCATIONS (live GPS feed)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bus_locations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bus_id      INTEGER NOT NULL,
    latitude    REAL    NOT NULL,
    longitude   REAL    NOT NULL,
    speed_kmh   REAL    DEFAULT 0,
    timestamp   TEXT    NOT NULL,  -- ISO-8601 UTC
    FOREIGN KEY (bus_id) REFERENCES buses(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bus_locations_bus_id   ON bus_locations(bus_id);
CREATE INDEX IF NOT EXISTS idx_bus_locations_timestamp ON bus_locations(timestamp);

-- ─────────────────────────────────────────────
-- TRIPS (active and completed)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS trips (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    bus_id          INTEGER NOT NULL,
    driver_id       INTEGER NOT NULL,
    start_time      TEXT,           -- ISO-8601 UTC
    end_time        TEXT,
    status          TEXT    NOT NULL DEFAULT 'pending', -- 'pending'|'active'|'completed'
    passenger_count INTEGER DEFAULT 0,
    direction       TEXT    NOT NULL DEFAULT 'inbound', -- 'inbound'|'outbound'
    FOREIGN KEY (bus_id)    REFERENCES buses(id)   ON DELETE RESTRICT,
    FOREIGN KEY (driver_id) REFERENCES drivers(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_trips_bus_id ON trips(bus_id);
CREATE INDEX IF NOT EXISTS idx_trips_status ON trips(status);

-- ─────────────────────────────────────────────
-- TRAVEL HISTORY (completed trip analytics)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS travel_history (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id             INTEGER NOT NULL UNIQUE,
    bus_id              INTEGER NOT NULL,
    route_id            INTEGER NOT NULL,
    trip_date           TEXT    NOT NULL,   -- YYYY-MM-DD
    day_of_week         INTEGER NOT NULL,   -- 0=Mon … 6=Sun
    start_time          TEXT    NOT NULL,
    end_time            TEXT    NOT NULL,
    duration_minutes    REAL    NOT NULL,
    peak_passenger_count INTEGER DEFAULT 0,
    direction           TEXT    NOT NULL DEFAULT 'inbound',
    FOREIGN KEY (trip_id)  REFERENCES trips(id)  ON DELETE CASCADE,
    FOREIGN KEY (bus_id)   REFERENCES buses(id)  ON DELETE RESTRICT,
    FOREIGN KEY (route_id) REFERENCES routes(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_history_bus_id      ON travel_history(bus_id);
CREATE INDEX IF NOT EXISTS idx_history_route_id    ON travel_history(route_id);
CREATE INDEX IF NOT EXISTS idx_history_trip_date   ON travel_history(trip_date);
CREATE INDEX IF NOT EXISTS idx_history_day_of_week ON travel_history(day_of_week);

-- ─────────────────────────────────────────────
-- PASSENGER EVENTS (board / exit log)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS passenger_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id     INTEGER NOT NULL,
    student_id  INTEGER NOT NULL,
    event_type  TEXT    NOT NULL,  -- 'board' | 'exit'
    stop_id     INTEGER NOT NULL,
    timestamp   TEXT    NOT NULL,
    FOREIGN KEY (trip_id)    REFERENCES trips(id)       ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES students(id)    ON DELETE RESTRICT,
    FOREIGN KEY (stop_id)    REFERENCES route_stops(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_passenger_events_trip_id ON passenger_events(trip_id);

-- ─────────────────────────────────────────────
-- PREDICTIONS (written by prediction_module.py weekly)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS predictions (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id                INTEGER NOT NULL,
    day_of_week             INTEGER NOT NULL,   -- 0=Mon … 6=Sun
    predicted_duration_min  REAL,
    high_demand_stop_id     INTEGER,
    avg_passenger_count     REAL,
    generated_at            TEXT    NOT NULL,   -- ISO-8601 UTC
    FOREIGN KEY (route_id)           REFERENCES routes(id)      ON DELETE CASCADE,
    FOREIGN KEY (high_demand_stop_id) REFERENCES route_stops(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_predictions_route_day ON predictions(route_id, day_of_week);

-- ─────────────────────────────────────────────
-- EMERGENCY ALERTS (SOS detection log)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS emergency_alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bus_id      INTEGER NOT NULL,
    trip_id     INTEGER,                   -- NULL if no active trip found at time of alert
    latitude    REAL,                      -- GPS coords at moment of detection
    longitude   REAL,
    audio_path  TEXT,                      -- path to saved emergency audio clip (NULL for normal)
    alert_type  TEXT    NOT NULL,          -- 'crash' | 'glass_break' | 'scream' | 'manual'
    confidence  REAL,                      -- model confidence 0.0–1.0 (NULL for manual SOS)
    timestamp   TEXT    NOT NULL,          -- ISO-8601 UTC
    is_resolved INTEGER NOT NULL DEFAULT 0, -- 0 = active, 1 = resolved by admin
    FOREIGN KEY (bus_id)  REFERENCES buses(id)  ON DELETE CASCADE,
    FOREIGN KEY (trip_id) REFERENCES trips(id)  ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_emergency_bus_id    ON emergency_alerts(bus_id);
CREATE INDEX IF NOT EXISTS idx_emergency_resolved  ON emergency_alerts(is_resolved);
CREATE INDEX IF NOT EXISTS idx_emergency_timestamp ON emergency_alerts(timestamp);
