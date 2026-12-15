"""End-to-end tests for the platform pipeline. Standard library only:

    python -m unittest discover tests

Each test runs against its own throwaway SQLite database.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database
from alerts import get_open_alerts_by_room, raise_or_resolve_alert, resolve_alert
from detection import DEFAULT_RULES, get_rules, load_rules, set_rules, validate_rules
from fastapi import HTTPException
from fault_analysis import evaluate_room
from ingestion_api import ingest_reading, resolve_open_alert
from rooms import create_rooms
from timeutils import normalize_timestamp, to_canonical
from validation import prepare_reading, validate_batch, validate_room

BASE_TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_reading(room_id="Room 101", minutes=0, **overrides):
    reading = {
        "room_id": room_id,
        "sensor_id": f"SEN-{room_id.replace(' ', '')}",
        "timestamp": to_canonical(BASE_TIME + timedelta(minutes=minutes)),
        "temperature": 22.0,
        "humidity": 50,
        "occupancy": 10,
        "energy": 4.0,
    }
    reading.update(overrides)
    return reading


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._original_path = database.DB_PATH
        database.DB_PATH = Path(self._tmp.name) / "test.db"

    def tearDown(self):
        database.DB_PATH = self._original_path
        self._tmp.cleanup()


class TimestampTests(unittest.TestCase):
    def test_offsets_and_naive_normalize_to_utc(self):
        self.assertEqual(
            normalize_timestamp("2026-01-01T15:30:00+05:30"),
            "2026-01-01T10:00:00.000000+00:00",
        )
        self.assertEqual(
            normalize_timestamp("2026-01-01T10:00:00"),
            "2026-01-01T10:00:00.000000+00:00",
        )


class ValidationTests(DatabaseTestCase):
    def test_valid_reading_has_no_issues(self):
        self.assertEqual(validate_room(make_reading()), [])

    def test_bad_values_are_reported(self):
        issues = validate_room(
            make_reading(temperature="hot", humidity=150, energy=None, timestamp="yesterday")
        )
        self.assertIn("unexpected sensor value: temperature='hot'", issues)
        self.assertIn("invalid range: humidity=150", issues)
        self.assertIn("missing value: energy", issues)
        self.assertIn("incorrect timestamp: 'yesterday'", issues)

    def test_future_timestamp_is_rejected(self):
        future = to_canonical(datetime.now(timezone.utc) + timedelta(hours=1))
        self.assertTrue(any("future" in i for i in validate_room(make_reading(timestamp=future))))

    def test_duplicate_within_batch(self):
        invalid = validate_batch([make_reading(), make_reading()])
        self.assertEqual(invalid, {"Room 101": ["duplicate reading"]})

    def test_duplicate_of_stored_reading(self):
        database.store_reading(make_reading())
        _, issues = prepare_reading(make_reading())
        self.assertEqual(issues, ["duplicate reading"])

    def test_generated_batch_is_valid(self):
        self.assertEqual(validate_batch(create_rooms(5)), {})


class StorageTests(DatabaseTestCase):
    def test_history_is_chronological_across_offsets(self):
        # 10:05 UTC sent with a +05:30 offset: as a raw string it would sort
        # before 10:00 UTC; once normalized it must come out as the latest.
        room, _ = prepare_reading(make_reading(minutes=0))
        database.store_reading(room)
        room, _ = prepare_reading(make_reading(timestamp="2026-01-01T15:35:00+05:30"))
        database.store_reading(room)

        latest = database.get_latest_reading("Room 101")
        self.assertEqual(latest["timestamp"], "2026-01-01T10:05:00.000000+00:00")

    def test_invalid_non_numeric_value_is_stored_as_null(self):
        room, issues = prepare_reading(make_reading(temperature="hot"))
        database.store_reading(room, issues)
        stored = database.get_latest_reading("Room 101")
        self.assertIsNone(stored["temperature"])
        self.assertEqual(stored["is_valid"], 0)


class RuleTests(unittest.TestCase):
    def setUp(self):
        # Always test against the built-in rules, even if BUILDING_RULES is
        # set in the terminal, and put the previous rules back afterwards.
        self.addCleanup(set_rules, get_rules())
        set_rules(DEFAULT_RULES)

    def test_normal_reading_has_no_fault(self):
        result = evaluate_room("Room 101", make_reading())
        self.assertIsNone(result["fault"])
        self.assertIsNone(result["severity"])

    def test_each_rule(self):
        cases = [
            ({"temperature": 29.5, "energy": 7.8}, "Possible HVAC problem", "HIGH"),
            ({"temperature": 29.0}, "Temperature too high", "MEDIUM"),
            ({"temperature": 16.0}, "Temperature too low", "MEDIUM"),
            ({"occupancy": 0, "energy": 4.5}, "Energy used in empty room", "MEDIUM"),
            ({"energy": 7.5}, "High energy use", "LOW"),
            ({"humidity": 70}, "Humidity too high", "LOW"),
            ({"humidity": 20}, "Humidity too low", "LOW"),
        ]
        for overrides, fault, severity in cases:
            with self.subTest(fault=fault):
                result = evaluate_room("Room 101", make_reading(**overrides))
                self.assertEqual(result["fault"], fault)
                self.assertEqual(result["severity"], severity)
                self.assertTrue(result["actions"])

    def test_note_explains_the_rule(self):
        result = evaluate_room("Room 101", make_reading(temperature=29.5, energy=7.8))
        self.assertEqual(result["note"], "Triggered because temperature > 26 °C and energy > 6 kW.")

    def test_default_rules_are_valid(self):
        validate_rules(DEFAULT_RULES)

    def test_office_file_matches_default_rules(self):
        # rules/office.json is the editable copy of DEFAULT_RULES.
        as_lists = {
            fault: {**rule, "conditions": [list(c) for c in rule["conditions"]]}
            for fault, rule in DEFAULT_RULES.items()
        }
        self.assertEqual(load_rules("rules/office.json"), as_lists)

    def test_custom_building_rules(self):
        set_rules({
            "Too warm": {
                "severity": "LOW",
                "conditions": [["temperature", ">", 23]],
                "actions": ["Open a window"],
            }
        })
        self.assertEqual(evaluate_room("Room 101", make_reading(temperature=24.0))["fault"], "Too warm")
        self.assertIsNone(evaluate_room("Room 101", make_reading(temperature=22.0))["fault"])

    def test_server_room_rules_load(self):
        set_rules(load_rules("rules/server_room.json"))
        result = evaluate_room("Room 101", make_reading(temperature=25.0, energy=6.5))
        self.assertEqual(result["fault"], "Possible cooling failure")
        self.assertEqual(result["severity"], "HIGH")

    def test_bad_rules_are_rejected(self):
        bad_rules = [
            {"X": {"severity": "URGENT", "conditions": [["temperature", ">", 1]], "actions": ["a"]}},
            {"X": {"severity": "LOW", "conditions": [["temprature", ">", 1]], "actions": ["a"]}},
            {"X": {"severity": "LOW", "conditions": [["temperature", "=>", 1]], "actions": ["a"]}},
            {"X": {"severity": "LOW", "conditions": [["temperature", ">", "hot"]], "actions": ["a"]}},
            {"X": {"severity": "LOW", "conditions": [], "actions": ["a"]}},
            {"X": {"severity": "LOW", "conditions": [["temperature", ">", 1]], "actions": []}},
        ]
        for rules in bad_rules:
            with self.subTest(rules=rules):
                with self.assertRaises(ValueError):
                    validate_rules(rules)


class FaultAndAlertTests(DatabaseTestCase):
    def test_alert_lifecycle(self):
        fault = {"fault": "Possible HVAC problem", "severity": "HIGH", "note": None, "actions": ["Check HVAC operation"]}
        normal = {"fault": None, "severity": None, "note": None, "actions": []}

        first = raise_or_resolve_alert("Room 101", fault)
        self.assertTrue(first["created"])
        self.assertEqual(first["alert"]["severity"], "HIGH")

        repeat = raise_or_resolve_alert("Room 101", fault)
        self.assertFalse(repeat["created"])
        self.assertEqual(repeat["alert"]["id"], first["alert"]["id"])

        cleared = raise_or_resolve_alert("Room 101", normal)
        self.assertTrue(cleared["resolved"])
        self.assertEqual(get_open_alerts_by_room(), {})

    def test_resolve_unknown_or_closed_alert(self):
        fault = {"fault": "Possible HVAC problem", "severity": "HIGH", "note": None, "actions": ["Check HVAC operation"]}
        alert_id = raise_or_resolve_alert("Room 101", fault)["alert"]["id"]
        self.assertTrue(resolve_alert(alert_id))
        self.assertFalse(resolve_alert(alert_id))
        self.assertFalse(resolve_alert(9999))


class IngestionApiTests(DatabaseTestCase):
    def test_valid_reading(self):
        response = ingest_reading(make_reading())
        self.assertTrue(response["valid"])
        self.assertEqual(response["issues"], [])

    def test_invalid_reading_is_stored_with_issues(self):
        response = ingest_reading(make_reading(temperature="hot", energy=None))
        self.assertFalse(response["valid"])
        self.assertIn("missing value: energy", response["issues"])
        self.assertEqual(database.get_latest_reading("Room 101")["is_valid"], 0)

    def test_missing_timestamp_gets_receive_time(self):
        reading = make_reading()
        del reading["timestamp"]
        response = ingest_reading(reading)
        self.assertTrue(response["valid"])
        self.assertTrue(response["timestamp"].endswith("+00:00"))

    def test_resent_reading_is_flagged_duplicate(self):
        ingest_reading(make_reading())
        response = ingest_reading(make_reading())
        self.assertEqual(response["issues"], ["duplicate reading"])

    def test_resolve_unknown_alert_is_404(self):
        with self.assertRaises(HTTPException) as caught:
            resolve_open_alert(9999)
        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
