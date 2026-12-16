"""Capture hover transition checkpoints for the project preview hotfix."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from base64 import b64decode
import os
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "screenshots" / "signal-recovery" / "hotfix-frames"
OUTPUT.mkdir(parents=True, exist_ok=True)
os.chdir(ROOT)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
projects = ["serein", "experiments", "browser", "voice"]
titles = {
    "serein": "SEREIN",
    "experiments": "Interactive Experiments",
    "browser": "Browser Tracker",
    "voice": "Live Voice to Text",
}
accents = {
    "serein": "rgb(34, 211, 238)",
    "experiments": "rgb(167, 139, 250)",
    "browser": "rgb(56, 189, 248)",
    "voice": "rgb(196, 242, 90)",
}
samples = [(0, "0000"), (250, "0250"), (1000, "1000"), (2000, "2000"), (2750, "2750")]


def center(link):
    box = link.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
        page = context.new_page()
        cdp = context.new_cdp_session(page)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for project in projects:
            page.goto(base)
            page.wait_for_load_state("networkidle")
            page.wait_for_selector(".project-orb")
            page.wait_for_timeout(300)
            link = page.locator(f'[data-project="{project}"]')
            deadline = time.monotonic() + 5
            page.mouse.move(*center(link))
            while time.monotonic() < deadline and page.locator(".orb-preview").get_attribute("aria-hidden") != "false":
                page.mouse.move(*center(link))
                page.wait_for_timeout(20)
            assert page.locator(".orb-preview").get_attribute("aria-hidden") == "false", f"{project} preview never opened"
            started = time.monotonic()
            for offset_ms, label in samples:
                target = started + offset_ms / 1000
                if offset_ms == 2750:
                    cancel_after_sample = max(1, int((target - time.monotonic()) * 1000) + 50)
                    page.evaluate("delay=>setTimeout(()=>window.dispatchEvent(new PointerEvent('pointermove',{clientX:5,clientY:5,pointerType:'mouse',bubbles:true})),delay)", cancel_after_sample)
                while time.monotonic() < target:
                    page.mouse.move(*center(link))
                    page.wait_for_timeout(min(30, max(1, int((target - time.monotonic()) * 1000))))
                page.mouse.move(*center(link))
                frame = cdp.send("Page.captureScreenshot", {"format": "png"})
                (OUTPUT / f"{project}-{label}ms.png").write_bytes(b64decode(frame["data"]))
            page.wait_for_function("document.querySelector('.orb-preview').getAttribute('aria-hidden') === 'true'", timeout=600)
            assert page.locator(".orb-preview").get_attribute("aria-hidden") == "true", f"{project} did not dismiss immediately on hover exit"
            page.wait_for_timeout(350)
            assert "/projects/" not in page.url, f"{project} navigated after hover exit"
            next_project = projects[(projects.index(project) + 1) % len(projects)]
            page.locator(f'[data-project="{next_project}"]').focus()
            preview = page.locator(".orb-preview")
            assert preview.get_attribute("aria-hidden") == "false", f"{project} to {next_project} preview switch stayed hidden"
            assert preview.locator("strong").text_content() == titles[next_project], f"stale preview title after switching {project} to {next_project}"
            assert preview.evaluate("e=>getComputedStyle(e).borderTopColor") == accents[next_project], f"stale preview accent after switching {project} to {next_project}"
            page.keyboard.press("Escape")
            assert preview.get_attribute("aria-hidden") == "true", f"{next_project} did not cancel on Escape"
        assert not errors, f"Browser errors: {errors}"
        print(f"PASS captured {len(projects) * len(samples)} transition frames; immediate exit, stale-content switch, and Escape checks passed in {OUTPUT}")
        browser.close()
finally:
    server.shutdown()
