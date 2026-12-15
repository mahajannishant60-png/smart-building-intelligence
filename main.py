"""Smart Building Intelligence Platform - Phase 7 prototype.

Generates simulated sensor readings for multiple rooms, validates them,
classifies faults using if/then threshold rules, raises/resolves
prioritized alerts with recommended actions, stores every reading in
SQLite, and prints a short temperature trend from history.
"""

from rooms import create_rooms
from validation import validate_batch
from fault_analysis import evaluate_room
from alerts import raise_or_resolve_alert, list_prioritized_open_alerts
from database import store_readings, get_trend

ROOM_COUNT = 5


def main():
    rooms = create_rooms(ROOM_COUNT)
    invalid = validate_batch(rooms)

    results = {
        room["room_id"]: evaluate_room(room["room_id"], room)
        for room in rooms
        if room["room_id"] not in invalid
    }
    store_readings(rooms, invalid)

    for room in rooms:
        print(
            f"{room['room_id']} [{room['sensor_id']}] {room['timestamp']}: "
            f"temp={room['temperature']}C "
            f"humidity={room['humidity']}% "
            f"occupancy={room['occupancy']} "
            f"energy={room['energy']}kW"
        )

        if room["room_id"] in invalid:
            for issue in invalid[room["room_id"]]:
                print(f"  INVALID: {issue}")
            continue

        result = results[room["room_id"]]
        outcome = raise_or_resolve_alert(room["room_id"], result)

        if result["fault"]:
            print(f"  FAULT [{result['severity']}]: {result['fault']}")
            if result["note"]:
                print(f"    note: {result['note']}")
            if outcome["created"]:
                alert = outcome["alert"]
                print(f"    ALERT #{alert['id']} [{alert['severity']}] recommended: {alert['recommended_actions']}")
        elif outcome["resolved"]:
            print("  Resolved: room back to normal.")

    open_alerts = list_prioritized_open_alerts()
    print(f"\nOpen alerts ({len(open_alerts)}), prioritized:")
    for alert in open_alerts:
        print(f"  [{alert['severity']}] {alert['room_id']}: {alert['fault']} (since {alert['created_at']})")

    sample_room_id = rooms[0]["room_id"]
    trend = get_trend(sample_room_id, "temperature")
    print(f"\n{sample_room_id} temperature history ({len(trend)} readings):")
    for timestamp, value in trend:
        print(f"  {timestamp}: {value}C")


if __name__ == "__main__":
    main()
