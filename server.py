"""Serve the local dashboard and two JSON endpoints, without external services."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from linecheck import Conflict, Invalid, initialize, record, report

HERE = Path(__file__).resolve().parent


def seed(db):
    for line in (HERE / "samples/events.jsonl").read_text().splitlines():
        record(db, json.loads(line))


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, mime="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/":
            self.send(200, (HERE / "index.html").read_bytes(), "text/html")
        elif self.path == "/api/report":
            self.send(200, report(self.server.db))
        else:
            self.send(404, {"error": "Unknown route"})

    def do_POST(self):
        if self.path != "/api/tests":
            return self.send(404, {"error": "Unknown route"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Send application/json"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.send(413, {"error": "Expected a 1–4096 byte JSON body"})
            answer = record(self.server.db, json.loads(self.rfile.read(size)))
        except Conflict as exc:
            self.send(409, {"error": str(exc)})
        except (ValueError, RecursionError) as exc:
            self.send(422, {"error": str(exc) if isinstance(exc, Invalid) else "Invalid JSON"})
        else:
            self.send(200 if answer["replay"] else 201, answer)


def make_server(db, host="127.0.0.1", port=0):
    initialize(db)
    server = ThreadingHTTPServer((host, port), Handler)
    server.db = db
    return server


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db", default="linecheck.db")
    cli.add_argument("--host", default="127.0.0.1")
    cli.add_argument("--port", type=int, default=8080)
    cli.add_argument("--demo", action="store_true", help="Load repeatable fictional data")
    args = cli.parse_args()
    with make_server(args.db, args.host, args.port) as httpd:
        if args.demo:
            seed(args.db)
        print(f"LineCheck at http://{args.host}:{args.port}", flush=True)
        httpd.serve_forever()
