import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from linecheck import Conflict, Invalid, evaluate, initialize, record, report
from server import make_server, seed

GOOD = dict(event_id="A", serial="PCB-01", station="ICT-01", lot="LOT-A", rail_mv=5000, idle_ma=18)


class Inspection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "boards.db"
        initialize(self.db)

    def test_inclusive_spec_and_neighbours(self):
        for key, lo, hi in [("rail_mv", 4750, 5250), ("idle_ma", 12, 45)]:
            for n, ok in [(lo-1, False), (lo, True), (hi, True), (hi+1, False)]:
                with self.subTest(key=key, n=n):
                    self.assertEqual(evaluate({**GOOD, key:n}), [] if ok else [key])

    def test_reject_bad_inputs_without_stock_change(self):
        for raw in [None, [], {}, dict(GOOD, extra=5), dict(GOOD, idle_ma=True),
                    dict(GOOD, rail_mv=5000.0), dict(GOOD, lot=""), dict(GOOD, serial="x y"),
                    dict(GOOD, idle_ma=-1), dict(GOOD, station=34)]:
            with self.assertRaises(Invalid):
                record(self.db, raw)
        self.assertIsNone(report(self.db)["fpy"])

    def test_retest_preserves_first_pass_and_replay_does_not_reopen(self):
        bad = dict(GOOD, rail_mv=0, idle_ma=90)
        self.assertEqual(record(self.db, bad)["reasons"], ["rail_mv", "idle_ma"])
        self.assertEqual(report(self.db)["held"], 1)
        record(self.db, dict(GOOD, event_id="B"))
        self.assertTrue(record(self.db, bad)["replay"])
        r = report(self.db)
        self.assertEqual((r["units"], r["tests"], r["released"], r["held"], r["fpy"]), (1,2,1,0,0))

    def test_immutable_event_and_serial(self):
        record(self.db, GOOD)
        for event in [dict(GOOD, idle_ma=22), dict(GOOD, event_id="B")]:
            with self.assertRaises(Conflict):
                record(self.db, event)
        self.assertEqual(report(self.db)["tests"], 1)

    def test_held_serial_cannot_change_lot(self):
        record(self.db, dict(GOOD, idle_ma=0))
        with self.assertRaises(Conflict):
            record(self.db, dict(GOOD, event_id="B", lot="LOT-B"))

    def test_concurrent_retries_release_once(self):
        with ThreadPoolExecutor(8) as pool:
            replies = list(pool.map(lambda _: record(self.db, GOOD), range(24)))
        self.assertEqual(sum(r["replay"] for r in replies), 23)
        self.assertEqual(report(self.db)["released"], 1)

    def test_simultaneous_distinct_events_for_same_serial(self):
        def run(i):
            try:
                return record(self.db, dict(GOOD, event_id=str(i)))["result"]
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(list(pool.map(run, range(6))).count("PASS"), 1)
        self.assertEqual(report(self.db)["tests"], 1)

    def test_demo_can_be_reloaded(self):
        seed(self.db)
        initialize(self.db)
        seed(self.db)
        r = report(self.db)
        self.assertEqual([r[k] for k in ("units","tests","fpy","released","held")], [12,13,75,10,2])
        self.assertEqual(r["defects"], {"rail_mv":2,"idle_ma":2})


class HTTP(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        srv = make_server(Path(temp.name)/"test.db")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.base = f"http://127.0.0.1:{srv.server_port}"

    def request(self, data=None, path="/api/tests", mime="application/json"):
        payload = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
        try:
            response = urlopen(Request(self.base+path, payload, {"Content-Type": mime}), timeout=4)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.load(response)

    def test_create_replay_conflict_report(self):
        self.assertEqual(self.request(GOOD)[0], 201)
        code, result = self.request(dict(reversed(list(GOOD.items()))))
        self.assertEqual((code, result["replay"]), (200, True))
        self.assertEqual(self.request(dict(GOOD, serial="B"))[0], 409)
        self.assertEqual(self.request(path="/api/report")[1]["released"], 1)

    def test_transport_errors(self):
        self.assertEqual(self.request(GOOD, mime="text/plain")[0], 415)
        self.assertEqual(self.request(b"{")[0], 422)
        self.assertEqual(self.request(b"a"*4097)[0], 413)
        self.assertEqual(self.request(path="/missing")[0], 404)
        self.assertEqual(self.request(GOOD, path="/missing")[0], 404)
