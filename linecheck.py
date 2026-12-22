"""Small, offline end-of-line tester simulator. Units are mV and mA."""
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

LIMITS = {"rail_mv": (4750, 5250), "idle_ma": (12, 45)}
FIELDS = {"event_id", "serial", "lot", "station", *LIMITS}
IDENTIFIER = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,31}")


class Invalid(ValueError):
    pass


class Conflict(ValueError):
    pass


def evaluate(event):
    """Distinguish a malformed test from a valid, out-of-spec measurement."""
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise Invalid("Expected exactly " + ", ".join(sorted(FIELDS)))
    for field in sorted(FIELDS - LIMITS.keys()):
        if not isinstance(event[field], str) or not IDENTIFIER.fullmatch(event[field]):
            raise Invalid(f"Invalid {field}. Use 1–32 uppercase letters, digits, - or _.")
    for field in LIMITS:
        if type(event[field]) is not int or not 0 <= event[field] <= 99999:
            raise Invalid(f"{field} must be an integer from 0 to 99999")
    return [k for k, (low, high) in LIMITS.items() if not low <= event[k] <= high]


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS tests (
            seq INTEGER PRIMARY KEY,
            event_id TEXT UNIQUE NOT NULL,
            serial TEXT NOT NULL,
            lot TEXT NOT NULL,
            payload TEXT NOT NULL,
            result TEXT NOT NULL CHECK (result IN ('PASS','HOLD')),
            received TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS by_serial ON tests(serial,seq);
        CREATE TABLE IF NOT EXISTS releases (
            serial TEXT PRIMARY KEY NOT NULL,
            event_id TEXT UNIQUE NOT NULL REFERENCES tests(event_id)
        );
        """)


def record(path, event):
    reasons = evaluate(event)
    result = "HOLD" if reasons else "PASS"
    payload = json.dumps(event, sort_keys=True)
    eid, serial, lot = (event[k] for k in ("event_id", "serial", "lot"))
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        # Serialize the lookup and write even when two testers post concurrently.
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT payload FROM tests WHERE event_id=?", (eid,)).fetchone()
        reply = dict(event_id=eid, serial=serial, result=result, reasons=reasons)
        if old:
            if old[0] != payload:
                raise Conflict("Event ID already belongs to a different measurement")
            return dict(reply, replay=True)
        last = db.execute("SELECT lot,result FROM tests WHERE serial=? ORDER BY seq DESC LIMIT 1",
                          (serial,)).fetchone()
        if last and last[0] != lot:
            raise Conflict("Serial belongs to another lot")
        if last and last[1] == "PASS":
            raise Conflict("Serial already released")
        db.execute("""INSERT INTO tests(event_id,serial,lot,payload,result,received)
                      VALUES(?,?,?,?,?,?)""",
                   (eid, serial, lot, payload, result, datetime.now(timezone.utc).isoformat()))
        if not reasons:
            db.execute("INSERT INTO releases VALUES(?,?)", (serial, eid))
        return dict(reply, replay=False)


def report(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("BEGIN")
        rows = db.execute("SELECT payload,result,received FROM tests ORDER BY seq").fetchall()
        released = db.execute("SELECT COUNT(*) FROM releases").fetchone()[0]
    history, first, latest, defects = [], {}, {}, Counter()
    for payload, result, received in rows:
        event = json.loads(payload)
        serial = event["serial"]
        reasons = evaluate(event)
        first.setdefault(serial, result)
        latest[serial] = result
        defects.update(reasons)
        history.append(dict(event, result=result, reasons=reasons, received=received))
    units = len(first)
    good = sum(r == "PASS" for r in first.values())
    return dict(units=units, released=released, held=sum(x == "HOLD" for x in latest.values()),
                tests=len(history), first_pass=good, fpy=round(100 * good / units, 1) if units else None,
                defects=dict(defects), history=history[::-1], limits=LIMITS)
