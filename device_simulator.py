"""Simulated IoT devices that publish readings to the ingestion API over
HTTP, the way real sensors/gateways would (instead of writing to the
database directly). Run ingestion_api.py first, then this script.
"""

import json
import time
import urllib.error
import urllib.request
from sensors import generate_reading
from timeutils import utc_now_iso

API_URL = "http://127.0.0.1:8000/readings"
DEVICE_COUNT = 5
INTERVAL_SECONDS = 5


def post_reading(reading):
    data = json.dumps(reading).encode("utf-8")
    request = urllib.request.Request(
        API_URL, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read())


def build_reading(device_index):
    room_id = f"Room {100 + device_index}"
    reading = {
        "room_id": room_id,
        "sensor_id": f"SEN-{room_id.replace(' ', '')}",
        "timestamp": utc_now_iso(),
    }
    reading.update(generate_reading(room_id))
    return reading


def run_once():
    for device_index in range(1, DEVICE_COUNT + 1):
        reading = build_reading(device_index)
        try:
            result = post_reading(reading)
        except urllib.error.HTTPError as error:
            print(f"{reading['room_id']}: ingestion API rejected reading (HTTP {error.code})")
            continue
        except urllib.error.URLError as error:
            print(f"{reading['room_id']}: could not reach ingestion API ({error.reason})")
            continue

        if not result["valid"]:
            print(f"{reading['room_id']}: INVALID {result['issues']}")
        elif result["fault"]:
            print(f"{reading['room_id']}: FAULT - {result['fault']}")
        else:
            print(f"{reading['room_id']}: ok")


def main():
    print(
        f"Simulating {DEVICE_COUNT} devices, posting to {API_URL} "
        f"every {INTERVAL_SECONDS}s. Press Ctrl+C to stop."
    )
    try:
        while True:
            run_once()
            time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
