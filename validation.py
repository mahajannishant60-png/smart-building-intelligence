"""Reading validation: missing values, invalid ranges, bad types,
bad timestamps, and duplicate readings."""

from datetime import datetime, timezone

from database import reading_exists
from timeutils import normalize_timestamp, parse_timestamp, utc_now_iso

REQUIRED_FIELDS = (
    "room_id",
    "sensor_id",
    "timestamp",
    "temperature",
    "humidity",
    "occupancy",
    "energy",
)

# Generous bounds - wider than the simulator's own ranges, since real
# sensors can report values outside the "normal" range without being wrong.
VALID_RANGES = {
    "temperature": (-40.0, 60.0),
    "humidity": (0, 100),
    "occupancy": (0, 1000),
    "energy": (0.0, 1000.0),
}

NUMERIC_FIELDS = VALID_RANGES.keys()


def validate_room(room):
    """Return a list of issue strings for one room reading. Empty list means valid."""
    issues = []

    for field in REQUIRED_FIELDS:
        if room.get(field) is None:
            issues.append(f"missing value: {field}")

    for field in ("room_id", "sensor_id"):
        value = room.get(field)
        if value is not None and not isinstance(value, str):
            issues.append(f"unexpected value: {field}={value!r}")

    for field in NUMERIC_FIELDS:
        if field not in room or room[field] is None:
            continue
        value = room[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            issues.append(f"unexpected sensor value: {field}={value!r}")
            continue
        low, high = VALID_RANGES[field]
        if not (low <= value <= high):
            issues.append(f"invalid range: {field}={value}")

    timestamp = room.get("timestamp")
    if timestamp is not None:
        try:
            if parse_timestamp(timestamp) > datetime.now(timezone.utc):
                issues.append(f"incorrect timestamp: {timestamp} is in the future")
        except (TypeError, ValueError):
            issues.append(f"incorrect timestamp: {timestamp!r}")

    return issues


def _duplicate_key(room):
    return (room.get("sensor_id"), room.get("timestamp"))


def is_stored_duplicate(room):
    """True if the same sensor already reported a reading at this timestamp."""
    sensor_id, timestamp = _duplicate_key(room)
    if sensor_id is None or timestamp is None:
        return False
    return reading_exists(sensor_id, timestamp)


def find_duplicates(rooms):
    """Return the room_ids of readings that duplicate an earlier reading -
    either earlier in this batch, or already stored in the database. A
    duplicate is the same sensor reporting at the same timestamp (e.g. a
    device resending a reading after a timeout)."""
    seen = set()
    duplicate_room_ids = []

    for room in rooms:
        key = _duplicate_key(room)
        if key in seen or is_stored_duplicate(room):
            duplicate_room_ids.append(room.get("room_id"))
        else:
            seen.add(key)

    return duplicate_room_ids


def validate_batch(rooms):
    """Return a dict of {room_id: [issues]} for rooms that have any issues."""
    results = {}

    for room in rooms:
        issues = validate_room(room)
        if issues:
            results[room["room_id"]] = issues

    for room_id in find_duplicates(rooms):
        results.setdefault(room_id, []).append("duplicate reading")

    return results


def prepare_reading(raw):
    """Turn an incoming reading (e.g. an API payload) into the platform's
    consistent format and validate it. Returns (room, issues).

    The timestamp is normalized to canonical UTC so stored readings sort
    correctly. If it's missing or unparseable, the receive time is stored
    instead (the issue text keeps the original value).
    """
    room = {field: raw.get(field) for field in REQUIRED_FIELDS}
    if room["timestamp"] is None:
        room["timestamp"] = utc_now_iso()

    issues = validate_room(room)

    try:
        room["timestamp"] = normalize_timestamp(room["timestamp"])
    except (TypeError, ValueError):
        room["timestamp"] = utc_now_iso()

    # Invalid readings are still stored for auditing, so fall back to a
    # placeholder rather than violating the NOT NULL id columns.
    for field in ("room_id", "sensor_id"):
        if not isinstance(room[field], str):
            room[field] = "unknown" if room[field] is None else str(room[field])

    if not issues and is_stored_duplicate(room):
        issues.append("duplicate reading")

    return room, issues
