"""Turn the rule result from detection.py into one explainable fault
classification: what is wrong, how serious it is, why, and what to check.
"""

from detection import describe_conditions, match_rule


def evaluate_room(room_id, reading):
    """Return a fault classification for one reading.

    `room_id` isn't used by the rules; it's kept so callers stay the same
    if per-room checks are added later.

    - fault: human-readable description, or None if nothing looks wrong
    - severity: "HIGH", "MEDIUM", "LOW", or None
    - note: which rule conditions were met
    - actions: list of recommended checks
    """
    fault, rule = match_rule(reading)
    if fault is None:
        return {"fault": None, "severity": None, "note": None, "actions": []}

    return {
        "fault": fault,
        "severity": rule["severity"],
        "note": f"Triggered because {describe_conditions(rule)}.",
        "actions": list(rule["actions"]),
    }
