"""Smart Building Intelligence Platform - Phase 7 dashboard.

Streamlit app: building overview, room status, prioritized alerts with
recommended actions (if/then threshold rules), and temperature/
energy trend charts, all read from the SQLite store built in Phase 3. A
button lets you generate a new simulated reading batch without leaving
the browser.

Room status and the fault count come from the open alerts, which are
updated by the same pipeline every time a reading arrives (here, from
main.py, or through the ingestion API). The page never re-runs the rules
itself, so every panel agrees with the others.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from rooms import create_rooms
from validation import validate_batch
from fault_analysis import evaluate_room
from alerts import (
    raise_or_resolve_alert,
    resolve_alert,
    list_prioritized_open_alerts,
    get_open_alerts_by_room,
)
from database import (
    store_readings,
    get_distinct_room_ids,
    get_latest_readings,
    get_room_history,
)

ROOM_COUNT = 5

st.set_page_config(page_title="Smart Building Intelligence Platform", layout="wide")
st.title("Smart Building Intelligence Platform")

if st.button("Generate new readings"):
    rooms = create_rooms(ROOM_COUNT)
    invalid = validate_batch(rooms)
    results = {
        room["room_id"]: evaluate_room(room["room_id"], room)
        for room in rooms
        if room["room_id"] not in invalid
    }
    store_readings(rooms, invalid)
    for room_id, result in results.items():
        raise_or_resolve_alert(room_id, result)
    st.success(f"Stored {len(rooms)} new readings ({len(invalid)} flagged invalid).")

room_ids = get_distinct_room_ids()

if not room_ids:
    st.info("No data yet. Click 'Generate new readings' above, or run `python main.py`.")
    st.stop()

latest = get_latest_readings()
valid_latest = {rid: r for rid, r in latest.items() if r and r["is_valid"]}
faults = get_open_alerts_by_room()

st.subheader("Building Overview")
col1, col2, col3, col4 = st.columns(4)
col1.metric("Rooms", len(room_ids))
avg_temp = sum(r["temperature"] for r in valid_latest.values()) / len(valid_latest) if valid_latest else 0
avg_energy = sum(r["energy"] for r in valid_latest.values()) / len(valid_latest) if valid_latest else 0
col2.metric("Avg Temperature", f"{avg_temp:.1f} C")
col3.metric("Avg Energy", f"{avg_energy:.1f} kW")
col4.metric("Active Faults", len(faults))

st.subheader("Room Status")
rows = []
for room_id in room_ids:
    reading = latest[room_id]
    if reading is None:
        status = "No data"
    elif not reading["is_valid"]:
        status = f"Invalid ({reading['issues']})"
    elif room_id in faults:
        status = f"FAULT ({faults[room_id]['severity']}): {faults[room_id]['fault']}"
    else:
        status = "Normal"

    rows.append(
        {
            "Room": room_id,
            "Timestamp": reading["timestamp"] if reading else "-",
            "Temp (C)": reading["temperature"] if reading else None,
            "Humidity (%)": reading["humidity"] if reading else None,
            "Occupancy": reading["occupancy"] if reading else None,
            "Energy (kW)": reading["energy"] if reading else None,
            "Status": status,
        }
    )
st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

st.subheader("Alerts")
open_alerts = list_prioritized_open_alerts()
if not open_alerts:
    st.success("No open alerts.")
else:
    for alert in open_alerts:
        left, right = st.columns([6, 1])
        left.warning(
            f"**[{alert['severity']}] {alert['room_id']}** - {alert['fault']}\n\n"
            f"Recommended: {alert['recommended_actions']}\n\n"
            f"Open since: {alert['created_at']}"
        )
        if right.button("Resolve", key=f"resolve-{alert['id']}"):
            resolve_alert(alert["id"])
            st.rerun()

st.subheader("Trends")
selected_room = st.selectbox("Room", room_ids)
history = get_room_history(selected_room, limit=50)

if history:
    df = pd.DataFrame(history).sort_values("timestamp")
    left, right = st.columns(2)
    left.plotly_chart(
        px.line(df, x="timestamp", y="temperature", title=f"{selected_room} - Temperature (C)"),
        width="stretch",
    )
    right.plotly_chart(
        px.line(df, x="timestamp", y="energy", title=f"{selected_room} - Energy (kW)"),
        width="stretch",
    )
else:
    st.info("No history for this room yet.")
