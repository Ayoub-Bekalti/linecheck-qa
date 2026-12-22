import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from server import make_server, seed


@unittest.skipUnless(shutil.which("node"), "Requires Node.js 20+")
class Client(unittest.TestCase):
    def test_javascript_against_api(self):
        with tempfile.TemporaryDirectory() as temp:
            with make_server(Path(temp) / "demo.db") as server:
                seed(server.db)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node", str(Path(__file__).with_name("client.mjs")),
                                    f"http://127.0.0.1:{server.server_port}"], check=True, timeout=15)
                finally:
                    server.shutdown()
