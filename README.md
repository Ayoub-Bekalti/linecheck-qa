# LineCheck · From board test to finished goods

A tester sends a measurement, loses the response and sends it again. How many boards reach the warehouse? **One**, even if the request arrives concurrently. LineCheck models a small PCB inspection station with traceable retests, first-pass yield and an inventory release ledger.

**Python · SQLite · JavaScript · REST · Playwright · Docker Compose**

## Try a retest in 60 seconds

Use Python 3.11+ with its standard library. Run the following from the repository root.

```sh
python server.py --demo
```

Open [the dashboard](http://127.0.0.1:8080). The fixture contains 12 fictional controller boards and 13 tests across two lots. Select **Run test** with the prefilled values to retest PCB-0006, then press it again to simulate a retry.

| Checkpoint | Tests | Held units | Finished units | First-pass yield |
| --- | ---: | ---: | ---: | ---: |
| Initial fixture | 13 | 2 | 10 | 75% |
| Retest within limits | 14 | 1 | 11 | 75% |
| Identical retry | 14 | 1 | 11 | 75% |

Change the idle current without changing the event ID. The service returns a conflict. For a fresh run, choose a new database with `python server.py --demo --db next.db`. To start empty, omit `--demo` and use a new database name.

### Docker option

```sh
docker compose up --build --wait
docker compose logs inspection
docker compose down
```

The named volume persists between starts. The host port is bound to loopback. Demo mode safely replays existing fixture events against the same database.

## Architecture

```mermaid
flowchart TD
    A[Operator dashboard] --> B[HTTP API]
    F[Synthetic tester events] --> C[Validate and evaluate]
    B --> C
    C --> D{Event and serial check}
    D -->|New event| E[(SQLite test history)]
    D -->|Retry or conflict| R[Return existing result or 409]
    E -->|First pass for serial| G[(Release ledger)]
    E --> H[Yield and hold report]
    G --> H
    H --> A
```

The server validates integer readings before entering the write transaction. SQLite serializes the event and serial checks with BEGIN IMMEDIATE. The test and release commit together. Unique identifiers protect the ledger. A failed board can be retested with a new event ID in the same lot. A released serial is terminal. Replaying a historical failure never reopens a board.

First-pass yield uses each serial’s first test. The on-hold count uses the latest result. History retains every test, so the HOLD filter initially shows three failures on two currently held boards and one recovered board. Each failed channel contributes separately to defect counts.

## API example

```sh
curl -i http://127.0.0.1:8080/api/tests -H 'Content-Type: application/json' \
  -d '{"event_id":"EV-0014","serial":"PCB-0006","lot":"L-26A","station":"ICT-01","rail_mv":4990,"idle_ma":32}'
curl -s http://127.0.0.1:8080/api/report
```

POST returns 201 for a recorded test, 200 for its replay, 409 for conflicting identity or a released serial, and 422 for invalid fields. A valid measurement outside limits records a HOLD. Identifiers use uppercase letters, digits, hyphens or underscores, starting with a letter or digit. The example accepts integer readings between 0 and 99999. The inclusive demo limits are 4750–5250 mV and 12–45 mA.

## Run the tests

```sh
python -m unittest tests.test_linecheck -v
# Add Node.js 20+ for the dashboard-to-API integration test
python -m unittest tests.test_dashboard -v
# Optional full browser suite in an isolated environment
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-ui.txt
python -m playwright install chromium
python -m unittest discover -v
```

On Windows use `.venv\\Scripts\\activate`. If Chromium is already installed, set CHROMIUM_PATH to its executable. The CI workflow also starts the Compose service and checks its JSON report.

[QA scenarios and reproduction notes](docs/test-plan.md) · [Sample events](samples/events.jsonl) · [Transaction logic](linecheck.py)

## Scope

All inputs are fictional. Limits illustrate a test specification. The demo has no hardware connection, PLC controls, authentication or external ERP transactions. Keep it local. It assumes one fixed specification and receipt-order processing. For a real deployment, version specifications, authenticate stations, paginate history and use a transactional outbox with a downstream idempotency key before connecting inventory systems.
