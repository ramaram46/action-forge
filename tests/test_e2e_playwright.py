"""Full real-browser Playwright end-to-end tests for ActionForge OS."""

from __future__ import annotations

import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from backend.app.main import create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _ServerThread(threading.Thread):
    def __init__(self, app, port: int) -> None:
        super().__init__(daemon=True)
        self.config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        self.server = uvicorn.Server(self.config)

    def run(self) -> None:
        self.server.run()

    def stop(self) -> None:
        self.server.should_exit = True


class PlaywrightE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        db_path = Path(cls._tmp.name) / "e2e_test.db"
        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.app = create_app(db_path=db_path)
        cls.srv = _ServerThread(cls.app, cls.port)
        cls.srv.start()

        # Wait for server socket readiness
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.stop()
        cls.srv.join(timeout=3)
        cls._tmp.cleanup()

    def test_full_user_journey_desktop_and_mobile(self) -> None:
        console_errors: list[str] = []
        page_errors: list[str] = []
        http_failures: list[str] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/bin/chromium",
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")
            page = context.new_page()

            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on(
                "response",
                lambda resp: http_failures.append(f"{resp.status} {resp.url}") if resp.status >= 400 else None,
            )

            page.goto(self.base_url, wait_until="networkidle")
            page.wait_for_selector("#arch-grid .arch-node")

            # Check single H1 and zero horizontal overflow on desktop
            self.assertEqual(page.locator("main h1, header h1").count(), 1)
            overflow_desktop = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            self.assertFalse(overflow_desktop, "Unexpected horizontal overflow on desktop")

            # 1. Architecture tab interaction + motion pause/play
            page.get_by_role("button", name="LAYER 03 Workflow Compiler").click()
            self.assertIn("Workflow Compiler", page.locator("#insp-title").text_content() or "")
            page.locator("#motion-toggle-btn").click()
            self.assertIn("Play motion", page.locator("#motion-toggle-label").text_content() or "")
            page.locator("#motion-toggle-btn").click()

            # 2. Studio tab: Load demo, compile, test harness, MCP dialog
            page.locator("#tab-studio").click()
            page.locator("#load-demo-recording-btn").click()
            self.assertEqual(page.locator("#captured-count").text_content(), "5")

            page.locator("#compile-btn").click()
            page.wait_for_function("document.querySelector('#compiled-details').hidden === false")
            page.locator("#run-sandbox-test-btn").click()
            page.wait_for_function("document.querySelector('#harness-conf-id').hidden === false")
            self.assertIn("CNF-", page.locator("#harness-conf-id").text_content() or "")

            page.locator("#view-mcp-btn").click()
            page.wait_for_selector("#mcp-dialog[open]")
            self.assertIn("inputSchema", page.locator("#mcp-json-pre").text_content() or "")
            page.keyboard.press("Escape")
            page.wait_for_function("!document.querySelector('#mcp-dialog').open")

            # 3. Runtime & Drift Repair tab
            page.locator("#tab-runtime").click()
            page.wait_for_selector("#contracts-deck .contract-card")
            page.locator(".btn-drift-c").first.click()
            page.wait_for_selector(".drift-banner")
            page.locator(".btn-repair-c").first.click()
            page.wait_for_function("document.querySelectorAll('.drift-banner').length === 0")

            # 4. Promptless & Sparring tab + High-risk Approval Dialog
            page.locator("#tab-triggers").click()
            page.locator("#trg-name").fill("E2E Nightly Audit")
            page.locator("#trigger-form button[type='submit']").click()
            page.wait_for_function("document.body.innerText.includes('E2E Nightly Audit')")
            page.locator(".btn-fire-trigger").first.click()

            # Test sparring practice evaluation
            page.locator("#spar-reasoning").fill("Verified unique ID and confirmed independent record diff before committing.")
            page.locator("#sparring-form button[type='submit']").click()
            page.wait_for_function("document.querySelector('#spar-feedback').hidden === false")
            self.assertIn("Strong", page.locator("#spar-strength-badge").text_content() or "")

            # 5. Settings & Theme Dialog (Dark -> Light -> System)
            page.locator("#open-settings-btn").click()
            page.wait_for_selector("#settings-dialog[open]")
            page.locator('input[name="theme-choice"][value="light"]').check()
            self.assertEqual(
                page.evaluate("document.querySelector('meta[name=\"color-scheme\"]').content"),
                "light",
            )
            page.locator('input[name="theme-choice"][value="light dark"]').check()
            page.locator(".btn-probe-model").first.click()
            page.keyboard.press("Escape")

            # 6. Mobile viewport responsiveness check
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#tab-runtime").click()
            overflow_mobile = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            self.assertFalse(overflow_mobile, "Unexpected horizontal overflow on mobile 390px")

            browser.close()

        self.assertEqual(console_errors, [], f"Console errors: {console_errors}")
        self.assertEqual(page_errors, [], f"Uncaught page errors: {page_errors}")
        self.assertEqual(http_failures, [], f"HTTP 4xx/5xx responses: {http_failures}")


if __name__ == "__main__":
    unittest.main()
