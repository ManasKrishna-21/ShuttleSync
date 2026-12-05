"""
backup.py — Nightly SQLite database backup utility.

Run manually:  python backup.py
Schedule (Windows Task Scheduler or cron) to run daily.
"""

import os
import shutil
from datetime import datetime

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DB_PATH    = os.path.join(BASE_DIR, "database.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")


def run_backup():
    if not os.path.exists(DB_PATH):
        print("✗  database.db not found — nothing to back up.")
        return

    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest   = os.path.join(BACKUP_DIR, f"database_{stamp}.db")
    shutil.copy2(DB_PATH, dest)
    print(f"✓  Backup saved: {dest}")

    # Keep only the 30 most recent backups
    files = sorted(
        [f for f in os.listdir(BACKUP_DIR) if f.endswith(".db")],
        reverse=True,
    )
    for old in files[30:]:
        os.remove(os.path.join(BACKUP_DIR, old))
        print(f"  Removed old backup: {old}")


if __name__ == "__main__":
    run_backup()
