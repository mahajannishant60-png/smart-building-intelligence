# Smart Building Intelligence Platform

A Python prototype that monitors simulated building sensors (temperature,
humidity, occupancy, energy), validates and stores every reading, detects
faults with simple if/then threshold rules, and raises prioritized alerts with
recommended actions, all visible on a Streamlit dashboard.

> **Educational simulation.** It does not control real HVAC equipment,
> diagnose real failures, or provide safety-critical recommendations. Any
> connection to real building equipment needs proper validation, security,
> fail-safe behavior, and professional engineering review.

## How a reading flows through the system

```
simulated sensors / devices
        │  (in-process, or HTTP POST /readings)
        ▼
validation      missing values, wrong types, out-of-range values,
                incorrect/future timestamps, duplicate readings
        ▼
fault rules     if/then rules stored in a RULES dictionary (detection.py),
                or loaded from a building's JSON file (rules/*.json)
        ▼
storage         SQLite (building.db): every reading, valid or not, plus alerts
        ▼
alerts          severity + recommended actions from the matching rule,
                one open alert per ongoing fault, auto-resolved when normal
        ▼
dashboard / API / CLI
```

### Fault rules

Rules are data, not code. Each rule has a fault name, a severity, one or
more conditions (`[field, operator, value]`, all must be true), and
recommended actions. Rules are checked top to bottom and the first one
that matches is the room's fault, so put the most serious rules first.

Allowed fields: `temperature`, `humidity`, `occupancy`, `energy`.
Allowed operators: `>`, `>=`, `<`, `<=`, `==`.

The built-in rules (`DEFAULT_RULES` in `detection.py`, same as
`rules/office.json`):

| # | If… | Then fault | Severity |
|---|---|---|---|
| 1 | temperature > 26 °C **and** energy > 6 kW | Possible HVAC problem | HIGH |
| 2 | temperature > 28 °C | Temperature too high | MEDIUM |
| 3 | temperature < 18 °C | Temperature too low | MEDIUM |
| 4 | occupancy = 0 **and** energy > 4 kW | Energy used in empty room | MEDIUM |
| 5 | energy > 7 kW | High energy use | LOW |
| 6 | humidity > 65 % | Humidity too high | LOW |
| 7 | humidity < 30 % | Humidity too low | LOW |
| – | none of the above | normal; any open alert for the room is resolved | – |

### Rules for a different building

Copy `rules/office.json` (or `rules/server_room.json`), edit the numbers,
add or remove rules, and point the `BUILDING_RULES` environment variable
at the file before starting the app:

```powershell
$env:BUILDING_RULES = "rules\server_room.json"
python main.py
```

The file is checked when the app starts; a typo (unknown field or
operator, bad severity, missing actions) stops it with a clear error
message. Remove the variable to go back to the built-in rules:

```powershell
Remove-Item Env:BUILDING_RULES
```

One JSON rule looks like this:

```json
"Possible HVAC problem": {
  "severity": "HIGH",
  "conditions": [["temperature", ">", 26], ["energy", ">", 6]],
  "actions": ["Check HVAC operation", "Check airflow"]
}
```

## Files

| File | Purpose |
|---|---|
| `sensors.py` | Simulated readings: each room has a stable baseline plus noise, with occasional injected HVAC faults |
| `rooms.py` | Builds a batch of readings for N rooms |
| `device_simulator.py` | Simulated devices that POST readings to the ingestion API every 5 s |
| `validation.py` | Reading validation and normalization (`validate_room`, `validate_batch`, `prepare_reading`) |
| `detection.py` | The `DEFAULT_RULES` dictionary, rule checking, and loading/validating a building's rule file |
| `rules/` | Per-building rule files (`office.json`, `server_room.json`) |
| `fault_analysis.py` | Turns the matching rule into fault, severity, note, and actions |
| `alerts.py` | Alert creation, reuse, auto/manual resolution, prioritization |
| `database.py` | SQLite schema, storage, history and trend queries |
| `devices.py` | Online/offline status per sensor (offline after 30 s silence) |
| `timeutils.py` | Canonical UTC timestamp handling |
| `ingestion_api.py` | FastAPI app (the network entry point) |
| `dashboard.py` | Streamlit operations dashboard |
| `main.py` | Command-line run: one batch of readings, printed results |
| `tests/` | Standard-library `unittest` suite |

## Setup

Requires Python 3.10+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Running

**Command line**, one batch of 5 rooms per run:

```powershell
python main.py
```

**Dashboard** at http://localhost:8501. Use "Generate new readings" to add data:

```powershell
streamlit run dashboard.py
```

**Ingestion API + simulated devices**, in two terminals:

```powershell
uvicorn ingestion_api:app --host 127.0.0.1 --port 8000
python device_simulator.py
```

Interactive API docs are at http://127.0.0.1:8000/docs.

**Tests:**

```powershell
python -m unittest discover tests
```

Each test uses a throwaway database, so `building.db` is not touched.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/readings` | Submit one reading. Returns validity, issues, fault, and alert |
| GET | `/devices` | Online/offline status of every sensor that has reported |
| GET | `/alerts` | Open alerts, most severe first |
| POST | `/alerts/{id}/resolve` | Manually resolve an open alert (404 if there's no open alert with that id) |

Example reading:

```json
{
  "room_id": "Room 102",
  "sensor_id": "SEN-Room102",
  "timestamp": "2026-09-25T14:30:00+05:30",
  "temperature": 28.1,
  "humidity": 52,
  "occupancy": 14,
  "energy": 7.2
}
```

- `timestamp` is optional (the receive time is used if it's missing).
  Any ISO 8601 offset is accepted and stored as UTC.
- Invalid readings are **stored with their issues** for auditing, but are
  not analyzed for faults. The response has `"valid": false` and lists
  the `issues`.
- A duplicate is the same `sensor_id` reporting the same `timestamp`
  again, e.g. a device resending after a timeout.

## Roadmap status

| Phase | Status |
|---|---|
| 1. Sensor simulation | done |
| 2. Real data model (ids, timestamps, validation) | done |
| 3. Database, history, trends | done (SQLite) |
| 4. Dashboard | done (Streamlit + Plotly) |
| 5. IoT integration | HTTP ingestion + device connectivity done; MQTT and real sensors not yet |
| 6. Machine learning | planned; not in this version (detection is rules-only) |
| 7. Automation | prioritized alerts, recommendations, and resolution tracking done; building-system integration is a logging stub only |

Possible next steps: machine-learning anomaly detection on top of the
rules, PostgreSQL/TimescaleDB, MQTT ingestion, and Docker.

## License

Personal/educational project. Add a license before distributing publicly.
