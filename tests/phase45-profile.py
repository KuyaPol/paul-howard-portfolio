"""Phase 4.5 evidence, route, accessibility, and responsive checks.
Run: python tests/phase45-profile.py"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os
import re
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
SHOTS = ROOT / "screenshots" / "phase45"
SHOTS.mkdir(parents=True, exist_ok=True)
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_): pass
server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
checks, errors = 0, []
def check(ok, label):
    global checks
    if not ok: errors.append(label)
    checks += 1

about = (ROOT / "about/index.html").read_text(encoding="utf-8")
home = (ROOT / "index.html").read_text(encoding="utf-8")
serein = (ROOT / "projects/serein.html").read_text(encoding="utf-8")
voice = (ROOT / "projects/live-voice-to-text.html").read_text(encoding="utf-8")
work = (ROOT / "work/index.html").read_text(encoding="utf-8")
network = (ROOT / "beyond-the-portfolio/index.html").read_text(encoding="utf-8")
check("Developer &amp; Digital Designer" in about, "approved identity retained")
check("earliest documented activity" in about and "2021" in about, "journey anchored to documented 2021 activity")
check("AMA College" not in about and "7,600+" not in about, "unconfirmed r?sum?-derived details removed from public About")
check(all(x in home for x in ["Web and software engineering", "Automation and data", "Interface design and interaction"]), "meaningful capability categories")
check("SEREIN" in about and "Browser Tracker" in about and "Caf" in about and "PC Tracker" in about, "skills tied to real project evidence")
check("ON HOLD" in serein and "simulation" in serein.lower() and "live agent product" in serein, "SEREIN evidence and status bounded")
check("v1.1" in voice and "unverified" in voice.lower() and "faster-whisper" in voice, "Voice to Text evidence and status bounded")
check("Lead Developer" in work and "School Project" in work and "evt-f1a221eb05271c" in work, "Grade 12 owner-reported role/evidence preserved")
check("node-id=\"voice\"" in network and "node-id=\"serein\"" in network, "Project Network nodes preserved")
check("phase45-owner-review.md" not in (ROOT / "build.mjs").read_text(encoding="utf-8"), "owner review note excluded from publication list")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for width, height, label in [(1440, 1000, "desktop"), (390, 844, "mobile")]:
        page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
        failures=[]
        page.on("pageerror", lambda e: failures.append(str(e)))
        for route in ["about/", "work/", "beyond-the-portfolio/", "projects/serein.html", "projects/live-voice-to-text.html"]:
            response = page.goto(f"{base}/{route}", wait_until="networkidle")
            check(response is not None and response.status == 200, f"{label}: route loads: {route}")
            page.wait_for_timeout(250)
            check(page.locator("h1").count() >= 1, f"{label}: route has primary heading: {route}")
            check(page.locator("body").evaluate("e => e.scrollWidth <= window.innerWidth + 1"), f"{label}: no horizontal overflow: {route}")
            check(not failures, f"{label}: no page errors: {route}")
            failures.clear()
        page.goto(f"{base}/about/", wait_until="networkidle")
        if label == "desktop": page.screenshot(path=str(SHOTS / "about-desktop-1440x1000.png"), full_page=True)
        else: page.screenshot(path=str(SHOTS / "about-mobile-390x844.png"), full_page=True)
        page.keyboard.press("Tab")
        check(page.locator(":focus").evaluate("e => e.classList.contains('skip-link')"), f"{label}: skip link receives first keyboard focus")
        page.keyboard.press("Tab")
        check(bool(page.locator(":focus").evaluate("e => e.getAttribute('aria-label') || e.textContent.trim()")), f"{label}: next keyboard target is named")
        if label == "desktop":
            page.goto(f"{base}/beyond-the-portfolio/", wait_until="networkidle")
            page.screenshot(path=str(SHOTS / "lab-desktop-1440x1000.png"), full_page=True)
        else:
            page.goto(f"{base}/beyond-the-portfolio/", wait_until="networkidle")
            page.screenshot(path=str(SHOTS / "lab-mobile-390x844.png"), full_page=True)
        page.close()
    browser.close()
server.shutdown()
if errors:
    raise SystemExit("FAILED (%d checks):\n- %s" % (checks, "\n- ".join(errors)))
print(f"PASS: {checks} Phase 4.5 checks; screenshots saved to {SHOTS}")
