"""Small durable SQLite store for a single local demonstration workspace."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock

DB = Path(os.environ.get("CHASER_DB", str(Path(__file__).resolve().parents[1]/"data"/"workspace.sqlite3")))
LOCK = RLock()

def load():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        row = db.execute("SELECT payload FROM workspace WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

def save(state):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("INSERT INTO workspace VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (json.dumps(state),))
