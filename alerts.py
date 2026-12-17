"""Phase 7 automation: turn a fault_analysis result into a prioritized,
trackable alert with recommended actions. Severity and actions come from
the matching rule in detection.py.

An open alert for a room is reused across consecutive readings that
report the same fault (so a persistent issue doesn't spam a new alert
every cycle), and is auto-resolved the moment that room reports back to
normal.

`notify_building_system` is a deliberate stub: this project is an
educational simulation and does not control real equipment. A real
integration would need validation, security, fail-safe behavior, and
professional engineering review (see the "Educational simulation" note
in the README).
"""

from database import connect
from timeutils import utc_now_iso

SEVERITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def notify_building_system(alert):
    """Stub only - logs what a real integration would send. Does not
    actuate any real equipment."""
    print(
        f"[building-system-stub] would notify: {alert['severity']} alert "
        f"in {alert['room_id']} - {alert['fault']}"
    )


def _get_open_alert(room_id, conn):
    row = conn.execute(
        "SELECT * FROM alerts WHERE room_id = ? AND status = 'open' ORDER BY created_at DESC LIMIT 1",
        (room_id,),
    ).fetchone()
    return dict(row) if row else None


def _resolve(conn, alert_id):
    """Resolve an open alert. Returns True if one was resolved, False if
    there's no open alert with that id."""
    cursor = conn.execute(
        "UPDATE alerts SET status = 'resolved', resolved_at = ? WHERE id = ? AND status = 'open'",
        (utc_now_iso(), alert_id),
    )
    return cursor.rowcount > 0


def raise_or_resolve_alert(room_id, result):
    """Update the alert record for a room from its latest fault_analysis
    result. Returns {"alert": dict|None, "created": bool, "resolved": bool}."""
    with connect() as conn:
        open_alert = _get_open_alert(room_id, conn)

        if result["fault"] is None:
            resolved = open_alert is not None
            if open_alert:
                _resolve(conn, open_alert["id"])
            return {"alert": None, "created": False, "resolved": resolved}

        if open_alert and open_alert["fault"] == result["fault"]:
            return {"alert": open_alert, "created": False, "resolved": False}

        resolved_previous = open_alert is not None
        if open_alert:
            _resolve(conn, open_alert["id"])

        severity = result["severity"]
        actions = "; ".join(result["actions"])
        created_at = utc_now_iso()

        cursor = conn.execute(
            """
            INSERT INTO alerts
                (room_id, created_at, fault, severity, recommended_actions, note, status)
            VALUES (?, ?, ?, ?, ?, ?, 'open')
            """,
            (room_id, created_at, result["fault"], severity, actions, result["note"]),
        )

        alert = {
            "id": cursor.lastrowid,
            "room_id": room_id,
            "created_at": created_at,
            "fault": result["fault"],
            "severity": severity,
            "recommended_actions": actions,
            "note": result["note"],
            "status": "open",
            "resolved_at": None,
        }

    notify_building_system(alert)
    return {"alert": alert, "created": True, "resolved": resolved_previous}


def resolve_alert(alert_id):
    """Manually resolve an alert (e.g. an operator acknowledging it fixed).
    Returns True if it was resolved, False if no open alert has that id."""
    with connect() as conn:
        return _resolve(conn, alert_id)


def list_alerts(status=None, limit=100):
    with connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM alerts WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    return [dict(row) for row in rows]


def list_prioritized_open_alerts():
    """Open alerts, HIGH severity first, then oldest first within a severity."""
    alerts = list_alerts(status="open")
    alerts.sort(key=lambda alert: (SEVERITY_RANK.get(alert["severity"], 3), alert["created_at"]))
    return alerts


def get_open_alerts_by_room():
    """{room_id: open alert} - the current fault state of each room."""
    return {alert["room_id"]: alert for alert in list_alerts(status="open", limit=1000)}
