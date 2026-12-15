"""Simulated sensor reading generation.

Each room has its own stable "personality" (baseline temperature,
humidity, occupancy and energy use) and readings vary around it with a
little noise, the way a real room behaves. Occasionally a simulated HVAC
fault is injected (room gets warmer while energy use climbs), so the
rule-based detector has something real to find instead of
flagging pure random noise.
"""

import random

TEMPERATURE_RANGE = (20.0, 30.0)
HUMIDITY_RANGE = (40, 70)
OCCUPANCY_RANGE = (0, 30)
ENERGY_RANGE = (3.0, 8.0)

FAULT_PROBABILITY = 0.05


def _clip(value, value_range):
    low, high = value_range
    return max(low, min(high, value))


def room_baseline(room_id):
    """Deterministic per-room normal operating point (same every run)."""
    rng = random.Random(room_id)
    return {
        "temperature": rng.uniform(21.0, 25.5),
        "humidity": rng.uniform(45, 60),
        "occupancy": rng.uniform(5, 20),
        "energy": rng.uniform(3.5, 5.5),
    }


def generate_reading(room_id, fault_probability=FAULT_PROBABILITY):
    """Return one simulated sensor reading for a room as a dict."""
    base = room_baseline(room_id)

    occupancy = base["occupancy"] + random.gauss(0, 3)
    temperature = base["temperature"] + random.gauss(0, 0.4)
    humidity = base["humidity"] + random.gauss(0, 2)
    # Energy use tracks how many people are in the room.
    energy = base["energy"] + 0.05 * (occupancy - base["occupancy"]) + random.gauss(0, 0.2)

    if random.random() < fault_probability:
        temperature += random.uniform(3.0, 5.0)
        energy += random.uniform(2.0, 3.0)

    return {
        "temperature": round(_clip(temperature, TEMPERATURE_RANGE), 1),
        "humidity": int(round(_clip(humidity, HUMIDITY_RANGE))),
        "occupancy": int(round(_clip(occupancy, OCCUPANCY_RANGE))),
        "energy": round(_clip(energy, ENERGY_RANGE), 1),
    }
