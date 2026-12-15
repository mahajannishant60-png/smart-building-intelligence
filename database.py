"""Historical reading storage (SQLite) and room history/trend queries."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "building.db"

TREND_FIELDS = ("temperature", "humidity", "occupancy", "energy")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn):
    """Create every table the platform uses, if missing."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id TEXT NOT NULL,
            sensor_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            temperature REAL,
            humidity REAL,
            occupancy REAL,
            energy REAL,
            is_valid INTEGER NOT NULL,
            issues TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_readings_room_time ON readings (room_id, timestamp)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_readings_sensor_time ON readings (sensor_id, timestamp)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            fault TEXT NOT NULL,
            severity TEXT NOT NULL,
            recommended_actions TEXT,
            note TEXT,
            status TEXT NOT NULL DEFAULT 'open',
            resolved_at TEXT
        )
        """
    )


@contextmanager
def connect():
    """Open a connection with the schema in place. Commits if the block
    succeeds, rolls back if it raises, and always closes the connection."""
    conn = get_connection()
    try:
        with conn:
            init_db(conn)
            yield conn
    finally:
        conn.close()


def _numeric_or_none(value):
    # Invalid readings are still stored for auditing, but a non-numeric value
    # (e.g. "hot") must not end up in a REAL column; the issues text keeps it.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def store_reading(room, issues=None, conn=None):
    """Persist one room reading. `issues` is the list of validation issue
    strings for this reading, if any."""
    if conn is None:
        with connect() as own_conn:
            store_reading(room, issues, conn=own_conn)
        return

    conn.execute(
        """
        INSERT INTO readings
            (room_id, sensor_id, timestamp, temperature, humidity, occupancy, energy, is_valid, issues)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            room.get("room_id"),
            room.get("sensor_id"),
            room.get("timestamp"),
            _numeric_or_none(room.get("temperature")),
            _numeric_or_none(room.get("humidity")),
            _numeric_or_none(room.get("occupancy")),
            _numeric_or_none(room.get("energy")),
            0 if issues else 1,
            "; ".join(issues) if issues else None,
        ),
    )


def store_readings(rooms, invalid):
    """Persist a batch of room readings. `invalid` is the {room_id: [issues]}
    dict returned by validate_batch."""
    with connect() as conn:
        for room in rooms:
            store_reading(room, invalid.get(room["room_id"]), conn=conn)


def reading_exists(sensor_id, timestamp):
    """True if this sensor already reported a reading at this exact
    timestamp - i.e. the incoming reading is a resend/duplicate."""
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM readings WHERE sensor_id = ? AND timestamp = ? LIMIT 1",
            (sensor_id, timestamp),
        ).fetchone()
    return row is not None


def get_room_history(room_id, limit=20):
    """Return the most recent readings for a room, newest first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM readings WHERE room_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
            (room_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def get_trend(room_id, field, limit=20):
    """Return [(timestamp, value), ...] for one field, oldest first."""
    if field not in TREND_FIELDS:
        raise ValueError(f"unknown trend field: {field}")

    history = get_room_history(room_id, limit=limit)
    history.reverse()
    return [(row["timestamp"], row[field]) for row in history]


def get_distinct_room_ids():
    with connect() as conn:
        rows = conn.execute("SELECT DISTINCT room_id FROM readings ORDER BY room_id").fetchall()
    return [row["room_id"] for row in rows]


def get_latest_reading(room_id):
    history = get_room_history(room_id, limit=1)
    return history[0] if history else None


def get_latest_readings():
    """Return {room_id: latest reading dict} for every known room."""
    return {room_id: get_latest_reading(room_id) for room_id in get_distinct_room_ids()}
