"""
app.py — ShuttleSync Flask entry point.

Run:  python app.py
LAN access:  http://<your-ip>:5000
"""

import os
from flask import Flask, render_template
from flask_cors import CORS

import config
from routes.driver_api  import driver_bp
from routes.student_api import student_bp
from routes.admin_api   import admin_bp
from services.prediction_module import start_prediction_scheduler


def create_app() -> Flask:
    template_dir = os.path.join(os.path.dirname(__file__), "templates")
    static_dir   = os.path.join(os.path.dirname(__file__), "static")

    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    app.secret_key = config.SECRET_KEY

    CORS(app)  # Allow all origins — fine for LAN-only deployment

    # ── Register blueprints ───────────────────────────────────────────────────
    app.register_blueprint(driver_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)

    # ── Page routes ───────────────────────────────────────────────────────────
    @app.route("/driver")
    def driver_page():
        return render_template("driver.html",
                               maps_key=config.GOOGLE_MAPS_API_KEY)

    @app.route("/student")
    def student_page():
        return render_template("student.html",
                               maps_key=config.GOOGLE_MAPS_API_KEY)

    @app.route("/admin")
    def admin_page():
        return render_template("admin.html",
                               maps_key=config.GOOGLE_MAPS_API_KEY)

    @app.route("/")
    def index():
        return render_template("index.html")

    # ── Health check ──────────────────────────────────────────────────────────
    @app.route("/health")
    def health():
        return {"status": "ok", "app": "ShuttleSync"}

    return app


if __name__ == "__main__":
    start_prediction_scheduler()
    app = create_app()

    # ── Real-time audio emergency detection (auto-SOS) ────────────────────────
    from audio_monitor import AudioMonitor
    import threading
    monitor = AudioMonitor(app)
    monitor_thread = threading.Thread(target=monitor.run, daemon=True)
    monitor_thread.start()
    # ─────────────────────────────────────────────────────────────────────────

    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
