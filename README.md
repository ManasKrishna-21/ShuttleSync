# ShuttleSync — Smart College Bus Tracking & Emergency SOS System

ShuttleSync is a LAN-ready, full-stack Flask web application for real-time college shuttle/bus tracking, passenger boarding management, ETA estimation, route analytics, and automated + manual emergency SOS alerting.

It provides three dedicated web portals (**Student**, **Driver**, and **Admin**) backed by a SQLite database, a Haversine + historical-speed ETA engine, a weekly trip prediction scheduler, and a TensorFlow/Keras CNN audio classifier for real-time emergency sound detection.

---

## Key Features

- **Three Role-Based Portals**
  - **Student Portal (`/student`)**: Live bus location on Google Maps, scheduled & real-time ETA to the student's assigned boarding stop and to college, trip status (`not_started` / `en_route`), and emergency status indicators.
  - **Driver Portal (`/driver`)**: Start/end inbound and outbound trips, stream live GPS coordinates (`navigator.geolocation`), log student boarding/exiting per stop, trigger a **Manual SOS**, and stream 5-second audio clips for automated emergency classification.
  - **Admin Portal (`/admin`)**: Fleet-wide live status map, route & stop load statistics, 30-day travel history & weekly summaries, emergency alert feed with audio clip logging and alert resolution, and weekly route predictions.
- **Real-Time & Scheduled ETA Engine (`services/eta_service.py`)**
  - Uses Haversine distance across ordered route stops combined with historical average bus speed (clamped between 10–80 km/h, with a 30 km/h fallback when no history exists).
  - Falls back to scheduled ETAs before a trip starts.
- **Automated Audio Emergency Detection & SOS (`audio_monitor.py`, `services/audio_classifier.py`, `services/sos_service.py`)**
  - **Server-side microphone daemon (`AudioMonitor`)**: Runs in a background thread when `app.py` starts, capturing 5-second windows via `sounddevice` and classifying them with the trained CNN (`models/best_model.keras` / `models/emergency_detector.h5`).
  - **Driver-side audio check (`/api/driver/audio_check`)**: Accepts 5-second audio uploads from the driver's device, extracts `128×128` Mel spectrograms using `librosa`, and triggers an SOS alert if an emergency class (`crash`, `glass_break` / `glass_breaking`, `scream`) exceeds the confidence threshold.
  - **Manual SOS (`/api/driver/manual_sos`)**: Immediate driver-triggered emergency alert bypassing the ML model.
  - **Cooldown & Privacy**: Enforces a 30-second cooldown per bus (`SOS_COOLDOWN_SECONDS`), deletes normal audio clips immediately, and persists emergency clips to `audio_clips/` while logging alerts to `emergency_alerts` and `sos_audio_log.csv`.
- **Weekly Analytics & Predictions (`services/prediction_module.py`)**
  - Background scheduler runs every Sunday at `23:00` local time to compute average trip duration, average passenger count, and high-demand stops per route and day of week.
- **Automated Database Backups (`backup.py`)**
  - Creates timestamped SQLite backups in `backups/` and retains the 30 most recent snapshots.

---

## Tech Stack

- **Backend**: Python 3.10+, Flask 3.0.3, Flask-CORS, `schedule`
- **Database**: SQLite (`database.db`, schema in `schema.sql`)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Google Maps JavaScript API
- **ML & Audio**: TensorFlow / Keras, `librosa`, `sounddevice`, `numpy`, `scipy`, `scikit-learn`, `matplotlib`

---

## Project Structure

```text
ShuttleSync/
├── .env.example               # Environment variables template (copy to .env)
├── .gitignore                 # Git ignore rules (.env, *.db, __pycache__, etc.)
├── LICENSE                    # Project license
├── README.md                  # Project documentation
├── app.py                     # Flask entry point (starts scheduler, AudioMonitor, and web server)
├── config.py                  # Loads .env & environment variables (API keys, server, DB settings)
├── database.py                # SQLite connection and query helpers
├── schema.sql                 # Database schema (10 tables + indexes)
├── seed.py                    # Seeds 34 buses/routes, stops, drivers, and students
├── seed_history.py            # Seeds historical trip data for analytics/predictions
├── backup.py                  # SQLite backup utility (keeps 30 most recent backups)
├── audio_monitor.py           # Real-time server microphone emergency detection daemon
├── feature_extractor.py       # Audio feature extraction helpers
├── verify_db.py               # Database verification script
├── credentials.txt            # Demo login credentials for students and drivers
├── requirements.txt           # Python dependencies
├── models/
│   ├── bus.py                 # Bus & GPS location data access
│   ├── route.py               # Route & stop data access
│   ├── trip.py                # Trip lifecycle data access
│   ├── user.py                # Driver & student authentication/queries
│   ├── emergency_detector.h5  # Trained Keras CNN model for /api/driver/audio_check
│   ├── best_model.keras       # Trained Keras CNN model for AudioMonitor
│   ├── classes.json           # Class labels for audio_classifier.py
│   ├── label_map.json         # Class index-to-label map for audio_monitor.py
│   └── constants.json         # Calibrated RMS, cooldown, and confidence thresholds
├── routes/
│   ├── driver_api.py          # /api/driver/* endpoints
│   ├── student_api.py         # /api/student/* endpoints
│   └── admin_api.py           # /api/admin/* endpoints (fleet, analytics, Fleet Population CRUD)
├── services/
│   ├── audio_classifier.py    # 128x128 Mel-spectrogram extraction & CNN inference
│   ├── sos_service.py         # Post-impact silence check & SOS alert persistence
│   ├── eta_service.py         # Haversine + historical speed ETA calculation
│   ├── location_service.py    # GPS processing & stop arrival detection (150m radius)
│   ├── passenger_service.py   # Student boarding/exit tracking
│   ├── history_tracker.py     # Records completed trips to travel_history
│   └── prediction_module.py   # Weekly route duration & demand prediction job
├── ml_training/               # Dataset preprocessing, training, and test scripts
├── templates/                 # index.html, student.html, driver.html, admin.html
├── static/                    # css/, js/, and img/ assets for each portal
└── audio_clips/               # Saved emergency audio clips (created on SOS trigger)
```

---

## Setup & Installation

### 1. Navigate to the Project Directory

```powershell
cd ShuttleSync
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Settings (`config.py`)

Edit `config.py` to set your Google Maps JavaScript API key and server/database options:

```python
GOOGLE_MAPS_API_KEY = "your-actual-google-maps-api-key"
HOST = "0.0.0.0"
PORT = 5000
DEBUG = True
DRIVER_UPDATE_INTERVAL = 30        # seconds
STUDENT_POLL_INTERVAL = 90         # seconds
STOP_ARRIVAL_RADIUS_METRES = 150   # metres
SECRET_KEY = "change-me-in-production"
```

> **Note:** The Google Maps API key is only required for rendering maps in the Student and Admin portals. All GPS, ETA, boarding, and SOS APIs work without it.

### 4. Initialize the Database

Run `seed.py` to create `database.db` from `schema.sql` and populate initial records (34 buses/routes across Palakkad & Thrissur regions, route stops, 34 drivers, and students):

```powershell
python seed.py
```

To wipe and re-seed the database from scratch:

```powershell
python seed.py --reset
```

#### Default Seeded Credentials

| Role | ID Range | Password |
| :--- | :--- | :--- |
| **Driver** | `D001` – `D034` | `password123` |
| **Student** | `S001`+ (3–6 per pickup stop) | `password123` |
| **Admin** | No login required (LAN-internal) | — |

---

## Running the Application

Start the Flask server from the project root:

```powershell
python app.py
```

When `app.py` starts, it:
1. Starts the weekly prediction scheduler (`Sunday 23:00`).
2. Starts the `AudioMonitor` background daemon thread.
3. Binds the Flask server to `0.0.0.0:5000`.

### Access URLs

| Portal | Local URL | LAN URL |
| :--- | :--- | :--- |
| **Landing Page** | `http://localhost:5000/` | `http://<server-ip>:5000/` |
| **Student Portal** | `http://localhost:5000/student` | `http://<server-ip>:5000/student` |
| **Driver Portal** | `http://localhost:5000/driver` | `http://<server-ip>:5000/driver` |
| **Admin Portal** | `http://localhost:5000/admin` | `http://<server-ip>:5000/admin` |
| **Health Check** | `http://localhost:5000/health` | `http://<server-ip>:5000/health` |

To find `<server-ip>` on Windows, run `ipconfig` and use your active IPv4 address.

---

## HTTPS / Geolocation on LAN

Modern browsers require a **secure context** (`https://` or `http://localhost`) for `navigator.geolocation` and microphone access (`MediaRecorder` / `getUserMedia`) on the Driver portal.

- **Local testing on the server machine**: Use `http://localhost:5000/driver`.
- **Testing from phones on the same LAN**: Generate a self-signed certificate (or use `mkcert`) and pass `ssl_context=('cert.pem', 'key.pem')` to `app.run(...)` in `app.py`:

```bash
openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 365 -nodes -subj "/CN=shuttlesync-local"
```

---

## Database Schema Overview

Defined in `schema.sql`:

| Table | Purpose |
| :--- | :--- |
| `buses` | Bus fleet records, capacity, `status` (`active`/`inactive`), and `emergency_status` |
| `routes` | Route names, regions, and 1-to-1 bus assignments |
| `route_stops` | Ordered GPS stops (`stop_order`) per route |
| `drivers` | Driver codes, contact info, bus assignment, and SHA-256 password hashes |
| `students` | Student codes, bus & boarding stop assignments, and profile details |
| `bus_locations` | Timestamped live GPS coordinates and speed (`speed_kmh`) |
| `trips` | Active and completed trips (`inbound`/`outbound`, `passenger_count`) |
| `travel_history` | Completed trip durations and peak passenger counts for analytics |
| `passenger_events` | Individual student `board` / `exit` event logs |
| `predictions` | Weekly route duration, average passenger count, and high-demand stop predictions |
| `emergency_alerts` | Automated and manual SOS logs with GPS, confidence, audio clip path, and resolution status |

---

## API Endpoints

### Driver API (`/api/driver`)
- `POST /api/driver/login` — Authenticate driver (`driver_id`, `password`)
- `POST /api/driver/start_route` — Start an active trip (`driver_id`, `bus_id`, `direction`)
- `POST /api/driver/update_location` — Post GPS coordinates (`bus_id`, `latitude`, `longitude`, `speed_kmh`)
- `POST /api/driver/passenger_board` — Log student boarding
- `POST /api/driver/passenger_exit` — Log student exit
- `POST /api/driver/end_route` — Complete active trip and record to `travel_history`
- `GET /api/driver/students?bus_id=<id>` — List students assigned to a bus
- `GET /api/driver/passengers?bus_id=<id>` — List currently boarded passengers
- `POST /api/driver/audio_check` — Upload 5s audio (`audio`, `bus_id`) for emergency CNN classification
- `POST /api/driver/manual_sos` — Trigger immediate manual SOS (`bus_id`)

### Student API (`/api/student`)
- `POST /api/student/login` — Authenticate student (`student_id`, `password`)
- `GET /api/student/bus_location?bus_id=<id>` — Get latest GPS coordinates for assigned bus
- `GET /api/student/eta?bus_id=<id>&stop_order=<n>&route_id=<id>` — Get live or scheduled ETA to stop & college
- `GET /api/student/trip_status?bus_id=<id>` — Get active trip & emergency status

### Admin API (`/api/admin`)
- `GET /api/admin/all_buses` — All buses with latest status
- `GET /api/admin/bus_status` — Live bus statuses, GPS coordinates, and `emergency_status`
- `GET /api/admin/route_stats` — Student count and bus status per route
- `GET /api/admin/all_routes_stops` — All routes with ordered stop coordinates
- `GET /api/admin/stop_load` — Student counts per boarding stop
- `GET /api/admin/passenger_history?days=30` — Completed trip history
- `GET /api/admin/weekly_summary` — 30-day average duration and passenger metrics per bus
- `GET /api/admin/emergency_alerts` — Active (unresolved) SOS alerts
- `GET /api/admin/alert_history` — Last 100 emergency alerts
- `POST /api/admin/resolve_alert` — Resolve an active alert (`alert_id`) and clear bus emergency flag

---

## Maintenance & ML Scripts

- **Manual Database Backup**:
  ```powershell
  python backup.py
  ```
- **Manual Prediction Run**:
  ```powershell
  python -c "from services.prediction_module import run_predictions; run_predictions()"
  ```
- **ML Training & Evaluation Pipeline (`ml_training/`)**:
  - `ml_training/datasets/` — Place raw audio class folders (`normal/`, `engine_noise/`, `glass_break/`, `crash/`, `scream/`) here before running `preprocess.py` (or use `download_dataset.py`).
  - `ml_training/processed/` — Generated `.npy` feature & label arrays (`X_train.npy`, `X_val.npy`, `y_train.npy`, `y_val.npy`).
  - `ml_training/_test_wav/` — Synthetic 5-second `.wav` test clips generated by `test_classifier.py`.

  | Script | Purpose |
  | :--- | :--- |
  | `ml_training/preprocess.py` | Extracts 128×128 Mel-spectrograms from `datasets/` into `processed/*.npy` |
  | `ml_training/train.py` | Trains `models/emergency_detector.h5` (5-class CNN) from `processed/` |
  | `ml_training/train_synthetic.py` | Generates synthetic audio and trains `emergency_detector.h5` without external datasets |
  | `ml_training/train_4class.py` | Trains the 4-class `models/best_model.keras` model for `audio_monitor.py` |
  | `ml_training/train_enhanced.py` | Enhanced training pipeline with augmentation and callbacks |
  | `ml_training/evaluate.py` | Evaluates `models/emergency_detector.h5` (accuracy, F1, confusion matrix) |
  | `ml_training/test_classifier.py` | End-to-end test of `services/audio_classifier.py` using generated `.wav` files |
  | `ml_training/live_api_test.py` | Sends test audio clips to `/api/driver/audio_check` against a running server |
  | `ml_training/create_mock_model.py` | Creates a lightweight mock `.h5` model for offline/CI testing |

  **Quick ML Workflow:**
  ```powershell
  # 1. Train on synthetic data (no external dataset required)
  python ml_training/train_synthetic.py

  # 2. Evaluate the trained model
  python ml_training/evaluate.py

  # 3. Run end-to-end classifier test
  python ml_training/test_classifier.py
  ```
