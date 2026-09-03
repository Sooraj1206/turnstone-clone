"""Run manually if you want to create the DB file before first launch:
    python -m scripts.init_db
Not required — api/main.py also calls init_db() on startup."""
from core.db import init_db

if __name__ == "__main__":
    init_db()
    print("Database initialized.")
