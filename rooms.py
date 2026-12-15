"""Multi-room data creation."""

from sensors import generate_reading
from timeutils import utc_now_iso


def create_rooms(count):
    """Return a list of room reading dicts, each with an id, sensor id,
    timestamp, and a simulated reading."""
    rooms = []
    for i in range(1, count + 1):
        room_id = f"Room {100 + i}"
        room = {
            "room_id": room_id,
            "sensor_id": f"SEN-{room_id.replace(' ', '')}",
            "timestamp": utc_now_iso(),
        }
        room.update(generate_reading(room_id))
        rooms.append(room)
    return rooms
