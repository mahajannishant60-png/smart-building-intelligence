"""Rule-based fault detection: if/then rules stored as data.

Every rule lives in one dictionary: fault name -> severity, conditions,
and recommended actions. A condition is (field, operator, threshold), e.g.
("temperature", ">", 26.0). A rule fires when ALL its conditions are true.

Rules are checked in the order they are written (most serious first), and
the first one that fires is the room's fault, because a room has at most
one open alert at a time.

Different buildings need different rules (a server room runs cooler than
an office). DEFAULT_RULES below is used unless the BUILDING_RULES
environment variable points to a JSON file with the same layout, e.g.
rules/server_room.json. No Python changes are needed for a new building.
"""

import json
import operator
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).parent

# The comparison symbols a rule may use, and what each one does.
OPERATORS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
}

# The reading fields a rule may test, and their units (for messages).
UNITS = {
    "temperature": "°C",
    "humidity": "%",
    "occupancy": "people",
    "energy": "kW",
}

SEVERITIES = ("HIGH", "MEDIUM", "LOW")

DEFAULT_RULES = {
    "Possible HVAC problem": {
        "severity": "HIGH",
        "conditions": [("temperature", ">", 26.0), ("energy", ">", 6.0)],
        "actions": ["Check HVAC operation", "Check airflow", "Check equipment status"],
    },
    "Temperature too high": {
        "severity": "MEDIUM",
        "conditions": [("temperature", ">", 28.0)],
        "actions": ["Check thermostat setting", "Check cooling is switched on"],
    },
    "Temperature too low": {
        "severity": "MEDIUM",
        "conditions": [("temperature", "<", 18.0)],
        "actions": ["Check thermostat setting", "Check heating is switched on"],
    },
    "Energy used in empty room": {
        "severity": "MEDIUM",
        "conditions": [("occupancy", "==", 0), ("energy", ">", 4.0)],
        "actions": ["Check for equipment left running", "Verify occupancy sensor reading"],
    },
    "High energy use": {
        "severity": "LOW",
        "conditions": [("energy", ">", 7.0)],
        "actions": ["Check for equipment left running"],
    },
    "Humidity too high": {
        "severity": "LOW",
        "conditions": [("humidity", ">", 65)],
        "actions": ["Check HVAC humidity control / ventilation"],
    },
    "Humidity too low": {
        "severity": "LOW",
        "conditions": [("humidity", "<", 30)],
        "actions": ["Check HVAC humidity control / humidifier"],
    },
}


def validate_rules(rules):
    """Raise ValueError with a clear message if a rules dictionary is
    malformed (typo in a field name, unknown operator, missing actions...).
    Hand-edited rule files are checked with this before they're used."""
    if not isinstance(rules, dict) or not rules:
        raise ValueError("rules must be a non-empty dictionary of fault name -> rule")

    for fault, rule in rules.items():
        where = f"rule {fault!r}"
        if not isinstance(rule, dict):
            raise ValueError(f"{where}: must be a dictionary")
        if rule.get("severity") not in SEVERITIES:
            raise ValueError(f"{where}: severity must be one of {SEVERITIES}")

        conditions = rule.get("conditions")
        if not isinstance(conditions, (list, tuple)) or not conditions:
            raise ValueError(f"{where}: needs at least one condition")
        for condition in conditions:
            if not isinstance(condition, (list, tuple)) or len(condition) != 3:
                raise ValueError(f"{where}: condition {condition!r} must be [field, operator, value]")
            field, op, value = condition
            if field not in UNITS:
                raise ValueError(f"{where}: unknown field {field!r}, use one of {tuple(UNITS)}")
            if op not in OPERATORS:
                raise ValueError(f"{where}: unknown operator {op!r}, use one of {tuple(OPERATORS)}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{where}: value {value!r} must be a number")

        actions = rule.get("actions")
        if not isinstance(actions, list) or not actions or not all(isinstance(a, str) for a in actions):
            raise ValueError(f"{where}: actions must be a non-empty list of text")


def load_rules(path):
    """Read and validate a building's rules from a JSON file. Rules are
    checked in the order they appear in the file."""
    path = Path(path)
    if not path.is_absolute() and not path.exists():
        path = PROJECT_DIR / path  # allow paths relative to the project folder
    with open(path, encoding="utf-8") as file:
        rules = json.load(file)
    validate_rules(rules)
    return rules


def _initial_rules():
    rules_file = os.environ.get("BUILDING_RULES")
    return load_rules(rules_file) if rules_file else DEFAULT_RULES


_active_rules = _initial_rules()


def get_rules():
    """The rules currently in use."""
    return _active_rules


def set_rules(rules):
    """Switch to a different rules dictionary (validated first)."""
    global _active_rules
    validate_rules(rules)
    _active_rules = rules


def describe_conditions(rule):
    """Plain-English version of a rule's conditions, e.g.
    "temperature > 26 °C and energy > 6 kW"."""
    return " and ".join(
        f"{field} {op} {value:g} {UNITS[field]}" for field, op, value in rule["conditions"]
    )


def _rule_fires(rule, room):
    return all(OPERATORS[op](room[field], value) for field, op, value in rule["conditions"])


def match_rule(room, rules=None):
    """Return (fault name, rule) for the first rule that fires, or
    (None, None) if the room looks normal."""
    rules = get_rules() if rules is None else rules
    for fault, rule in rules.items():
        if _rule_fires(rule, room):
            return fault, rule
    return None, None


def check_room(room, rules=None):
    """Return the name of the fault, or None if the room looks normal."""
    fault, _ = match_rule(room, rules)
    return fault
