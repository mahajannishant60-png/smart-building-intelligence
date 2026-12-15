"""Smart Building Intelligence Platform - Phase 7 ingestion API.

HTTP endpoint real (or simulated) devices POST readings to. This is the
"IoT / Data Ingestion" layer from the architecture diagram: it converts
incoming readings into the platform's consistent format, validates them,
stores them, runs fault detection, and raises/resolves prioritized
alerts - the same pipeline main.py and the dashboard use, just reachable
over the network instead of in-process.
"""

from typing import Any

from fastapi import Body, FastAPI, HTTPException

from fault_analysis import evaluate_room
from alerts import raise_or_resolve_alert, resolve_alert, list_prioritized_open_alerts
from database import store_reading
from devices import get_device_statuses, OFFLINE_AFTER_SECONDS
from validation import prepare_reading

app = FastAPI(title="Smart Building Intelligence Platform - Ingestion API")


@app.post("/readings")
def ingest_reading(reading: dict[str, Any] = Body(...)):
    """Accept one device reading, validate it, store it, and report back
    whether it was valid and whether it triggered a fault.

    The body is taken as raw JSON on purpose: the platform's own validation
    (missing values, wrong types, bad ranges, bad timestamps, duplicates)
    decides what's invalid, and invalid readings are still stored with
    their issues for auditing rather than being rejected outright.
    """
    room, issues = prepare_reading(reading)

    result = None if issues else evaluate_room(room["room_id"], room)
    store_reading(room, issues)
    alert_outcome = None if issues else raise_or_resolve_alert(room["room_id"], result)

    return {
        "stored": True,
        "valid": not issues,
        "issues": issues,
        "timestamp": room["timestamp"],
        "fault": result["fault"] if result else None,
        "severity": result["severity"] if result else None,
        "note": result["note"] if result else None,
        "alert": alert_outcome["alert"] if alert_outcome else None,
    }


@app.get("/devices")
def list_devices():
    """Connectivity status for every sensor that has ever reported in.
    A device is considered offline if it hasn't posted a reading in the
    last OFFLINE_AFTER_SECONDS seconds."""
    return {
        "offline_after_seconds": OFFLINE_AFTER_SECONDS,
        "devices": get_device_statuses(),
    }


@app.get("/alerts")
def list_open_alerts():
    """Open alerts, most severe first."""
    return list_prioritized_open_alerts()


@app.post("/alerts/{alert_id}/resolve")
def resolve_open_alert(alert_id: int):
    """Manually resolve an alert (e.g. an operator confirming it's fixed)."""
    if not resolve_alert(alert_id):
        raise HTTPException(status_code=404, detail=f"No open alert with id {alert_id}")
    return {"resolved": True, "alert_id": alert_id}
