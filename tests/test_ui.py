"""Optional Chromium end-to-end checks against an isolated, seeded server."""
import os
import tempfile
import threading
import unittest
from pathlib import Path

from server import make_server, seed

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "Install requirements-ui.txt for Chromium tests")
class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        server = make_server(Path(temp.name) / "demo.db")
        seed(server.db)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        p = self.page = self.browser.new_page(viewport={"width":1300, "height":920})
        self.addCleanup(p.close)
        p.goto(f"http://127.0.0.1:{server.server_port}")
        expect(p.locator("#released")).to_have_text("10")

    def test_operator_retests_and_replays(self):
        p = self.page
        if os.getenv("CAPTURE"):
            p.screenshot(path="docs/inspection.png")
        button = p.get_by_role("button", name="Run test")
        button.click()
        expect(p.locator("#released")).to_have_text("11")
        expect(p.locator("#held")).to_have_text("1")
        expect(p.locator("#yield")).to_have_text("75%")
        button.click()
        expect(p.locator("output")).to_contain_text("Replay ignored")
        p.get_by_label("Idle (mA)").fill("25")
        button.click()
        expect(p.locator("output")).to_contain_text("different measurement")
        expect(p.locator("tbody tr")).to_have_count(14)

    def test_mobile_history_filter(self):
        p = self.page
        p.set_viewport_size({"width":390, "height":844})
        p.get_by_label("Filter results").select_option(label="HOLD")
        expect(p.locator("tbody tr")).to_have_count(3)
        expect(p.locator("tbody tr").first).to_contain_text("Rail + Idle")
        self.assertTrue(p.evaluate("document.body.scrollWidth <= innerWidth"))
