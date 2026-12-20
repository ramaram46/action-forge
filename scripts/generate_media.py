"""Generate high-resolution screenshots, animated GIF, and MP4 demo video from the live UI."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn
from playwright.sync_api import sync_playwright

from backend.app.main import create_app


MEDIA_DIR = ROOT / "docs" / "media"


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


def main() -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        db_path = tmp_path / "media_demo.db"
        video_dir = tmp_path / "video"
        video_dir.mkdir(parents=True, exist_ok=True)

        port = _find_free_port()
        base_url = f"http://127.0.0.1:{port}"
        srv = _ServerThread(create_app(db_path=db_path), port)
        srv.start()

        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path="/usr/bin/chromium",
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )

                # 1. Capture crisp high-res screenshots (1400x880)
                ctx_shots = browser.new_context(viewport={"width": 1400, "height": 880}, color_scheme="dark")
                page = ctx_shots.new_page()
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_selector("#arch-grid .arch-node")
                page.wait_for_timeout(450)
                page.get_by_role("button", name="LAYER 03 Workflow Compiler").click()
                page.wait_for_timeout(300)
                page.screenshot(path=str(MEDIA_DIR / "hero-architecture-dark.png"))

                # Light mode architecture capture
                page.locator("#open-settings-btn").click()
                page.wait_for_selector("#settings-dialog[open]")
                page.wait_for_timeout(300)
                page.screenshot(path=str(MEDIA_DIR / "step-5-models-vault.png"))
                page.locator('input[name="theme-choice"][value="light"]').check()
                page.wait_for_timeout(200)
                page.keyboard.press("Escape")
                page.wait_for_function("!document.querySelector('#settings-dialog').open")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(450)
                page.screenshot(path=str(MEDIA_DIR / "hero-architecture-light.png"))

                # Switch back to dark for consistent crisp step guide visuals
                page.locator("#open-settings-btn").click()
                page.wait_for_selector("#settings-dialog[open]")
                page.locator('input[name="theme-choice"][value="dark"]').check()
                page.keyboard.press("Escape")
                page.wait_for_function("!document.querySelector('#settings-dialog').open")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(450)

                # Step 1: Record & Compile a distinct workflow
                page.locator("#tab-studio").click()
                page.wait_for_timeout(350)
                page.locator("#load-demo-recording-btn").click()
                page.locator("#wf-title").fill("Stage Invoice Claim")
                page.wait_for_timeout(250)
                page.locator("#compile-btn").click()
                page.wait_for_function("document.querySelector('#compiled-details').hidden === false")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(350)
                page.screenshot(path=str(MEDIA_DIR / "step-1-record-compile.png"), full_page=True)

                # Step 2: Sandbox Test Harness Verification
                page.locator("#run-sandbox-test-btn").click()
                page.wait_for_function("document.querySelector('#harness-conf-id').hidden === false")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(350)
                page.screenshot(path=str(MEDIA_DIR / "step-2-sandbox-verify.png"), full_page=True)

                # Step 3: Runtime & Drift Quarantine
                page.locator("#tab-runtime").click()
                page.wait_for_timeout(350)
                page.locator(".btn-drift-c").first.click()
                page.wait_for_selector(".drift-banner")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(350)
                page.screenshot(path=str(MEDIA_DIR / "step-3-drift-quarantine.png"), full_page=True)
                page.locator(".btn-repair-c").first.click()
                page.wait_for_function("document.querySelectorAll('.drift-banner').length === 0")
                page.wait_for_timeout(250)

                # Step 4: Promptless Triggers & Human Sparring
                page.locator("#tab-triggers").click()
                page.wait_for_timeout(350)
                page.locator("#spar-reasoning").fill(
                    "Verified target record diff, unique claimant ID, and zero duplicate alert before execution."
                )
                page.locator("#sparring-form button[type='submit']").click()
                page.wait_for_function("document.querySelector('#spar-feedback').hidden === false")
                page.evaluate("document.getElementById('toast-banner').hidden = true")
                page.wait_for_timeout(350)
                page.screenshot(path=str(MEDIA_DIR / "step-4-triggers-sparring.png"), full_page=True)
                ctx_shots.close()

                # 2. Record deterministic 10-fps frames for smooth MP4 + GIF (uses system ffmpeg)
                frames_dir = tmp_path / "frames"
                frames_dir.mkdir(parents=True, exist_ok=True)
                ctx_vid = browser.new_context(viewport={"width": 1280, "height": 760}, color_scheme="dark")
                vp = ctx_vid.new_page()
                vp.goto(base_url, wait_until="networkidle")
                vp.wait_for_selector("#arch-grid .arch-node")

                frame_idx = 0

                def capture_span(ms: int, step_ms: int = 100) -> None:
                    nonlocal frame_idx
                    ticks = max(1, ms // step_ms)
                    for _ in range(ticks):
                        frame_idx += 1
                        vp.screenshot(path=str(frames_dir / f"frame_{frame_idx:04d}.png"))
                        vp.wait_for_timeout(step_ms)

                capture_span(1000)
                vp.get_by_role("button", name="LAYER 03 Workflow Compiler").click()
                capture_span(800)
                vp.get_by_role("button", name="LAYER 07 Drift Monitor & Repair Loop").click()
                capture_span(800)

                vp.locator("#tab-studio").click()
                capture_span(700)
                vp.locator("#load-demo-recording-btn").click()
                capture_span(600)
                vp.locator("#compile-btn").click()
                capture_span(800)
                vp.locator("#run-sandbox-test-btn").click()
                capture_span(1000)

                vp.locator("#tab-runtime").click()
                capture_span(800)
                vp.locator(".btn-drift-c").first.click()
                capture_span(1000)
                vp.locator(".btn-repair-c").first.click()
                capture_span(1000)

                vp.locator("#tab-triggers").click()
                capture_span(800)
                vp.locator(".btn-fire-trigger").first.click()
                capture_span(900)

                vp.locator("#open-settings-btn").click()
                capture_span(1000)
                vp.keyboard.press("Escape")
                capture_span(500)
                ctx_vid.close()
                browser.close()

            # 3. Encode crisp MP4 & high-quality animated GIF using system ffmpeg
            mp4_out = MEDIA_DIR / "actionforge-demo.mp4"
            gif_out = MEDIA_DIR / "actionforge-walkthrough.gif"
            palette_path = tmp_path / "palette.png"
            frame_pattern = str(frames_dir / "frame_%04d.png")

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-framerate",
                    "10",
                    "-i",
                    frame_pattern,
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-crf",
                    "22",
                    str(mp4_out),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-framerate",
                    "10",
                    "-i",
                    frame_pattern,
                    "-vf",
                    "scale=960:-1:flags=lanczos,palettegen=stats_mode=diff",
                    str(palette_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-framerate",
                    "10",
                    "-i",
                    frame_pattern,
                    "-i",
                    str(palette_path),
                    "-lavfi",
                    "scale=960:-1:flags=lanczos [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=4",
                    str(gif_out),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            print("Generated media files:")
            for item in sorted(MEDIA_DIR.iterdir()):
                size_kb = round(item.stat().st_size / 1024, 1)
                print(f" - {item.name}: {size_kb} KB")
        finally:
            srv.stop()
            srv.join(timeout=3)


if __name__ == "__main__":
    main()
