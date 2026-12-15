"""Device connectivity: is each known sensor still reporting in?"""

from datetime import datetime, timezone

from database import get_distinct_room_ids, get_latest_reading
from timeutils import parse_timestamp

OFFLINE_AFTER_SECONDS = 30


def get_device_statuses():
    """Return {sensor_id: {room_id, last_seen, seconds_since_last_reading, status}}
    for every sensor that has ever reported a reading."""
    now = datetime.now(timezone.utc)
    statuses = {}

    for room_id in get_distinct_room_ids():
        latest = get_latest_reading(room_id)
        if latest is None:
            continue

        age = (now - parse_timestamp(latest["timestamp"])).total_seconds()
        statuses[latest["sensor_id"]] = {
            "room_id": room_id,
            "last_seen": latest["timestamp"],
            "seconds_since_last_reading": round(age, 1),
            "status": "online" if age <= OFFLINE_AFTER_SECONDS else "offline",
        }

    return statuses
