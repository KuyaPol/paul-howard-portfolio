"""Run with Python + Playwright already installed. No install/build required."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os
import time
from playwright.sync_api import sync_playwright

os.chdir(Path(os.environ.get("SITE_ROOT", Path(__file__).resolve().parents[1])))

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

PROJECTS = [
    ("Browser Tracker", "projects/browser-tracker.html"),
    ("Live Voice to Text", "projects/live-voice-to-text.html"),
    ("Interactive Experiments", "projects/interactive-experiments.html"),
    ("SEREIN", "projects/serein.html"),
    ("Café Common Ground", "projects/cafe.html"),
]

errors = []
checks = 0

def check(value, label):
    global checks
    assert value, label
    checks += 1

def open_home(page, mobile=False):
    page.goto(base)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("() => window.__signalSphere && window.__signalSphere.projectPoints().length === 5")
    page.wait_for_timeout(400)

def front_point(page, min_z=0.05, follow_index=None):
    """Return a visible front-facing project point in client coordinates."""
    return page.evaluate("""([minZ, followIndex]) => {
      const mount = document.querySelector('[data-signal-sphere]');
      if (!mount) return null;
      const rect = mount.getBoundingClientRect();
      const points = (window.__signalSphere?.projectPoints() || []).filter(Boolean);
      const candidates = points.filter((point) => point.z > minZ)
        .filter((point) => followIndex === null || point.index === followIndex)
        .filter((point) => {
          const x = rect.left + point.x;
          const y = rect.top + point.y;
          return x > 40 && x < window.innerWidth - 40 && y > 40 && y < window.innerHeight - 40;
        })
        .sort((a, b) => b.z - a.z);
      const point = candidates[0];
      return point ? {index: point.index, project: point.project, x: rect.left + point.x, y: rect.top + point.y} : null;
    }""", [min_z, follow_index])

def wait_for_point(page, timeout=8.0, min_z=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        point = front_point(page, min_z)
        if point:
            return point
        page.wait_for_timeout(80)
    return None

def hover_point(page, point, seconds=0.6):
    """Keep the pointer on a rotating node so hover state stays engaged."""
    end = time.monotonic() + seconds
    state = None
    while time.monotonic() < end:
        current = front_point(page, -2, point["index"]) or point
        page.mouse.move(current["x"], current["y"])
        page.wait_for_timeout(60)
        state = page.evaluate("""() => {
          const card = document.querySelector('.signal-sphere__card');
          const rect = card.getBoundingClientRect();
          const hero = document.querySelector('.scene-hero');
          return {
            visible: card.classList.contains('is-visible'),
            name: card.querySelector('.signal-sphere__name').textContent.trim(),
            hovered: window.__signalSphere.hovered(),
            cursor: getComputedStyle(hero).cursor,
            angle: window.__signalSphere.angle(),
            speed: window.__signalSphere.speed(),
            rect: {x: rect.x, y: rect.y, width: rect.width, height: rect.height},
            viewport: {width: window.innerWidth, height: window.innerHeight}
          };
        }""")
    return state

def card_checks(state, project_index, label):
    check(state["visible"], f"{label}: card is visible")
    check(state["hovered"] >= 0, f"{label}: a project node is hovered")
    check(state["name"] == PROJECTS[project_index][0],
          f"{label}: card shows {PROJECTS[project_index][0]!r}, got {state['name']!r}")
    check(state["cursor"] == "pointer", f"{label}: cursor is pointer")
    rect = state["rect"]
    check(rect["width"] > 0 and rect["height"] > 0, f"{label}: card has size")
    check(rect["x"] >= 0 and rect["y"] >= 0, f"{label}: card starts inside viewport")
    check(rect["x"] + rect["width"] <= state["viewport"]["width"] + 1, f"{label}: card fits horizontally")
    check(rect["y"] + rect["height"] <= state["viewport"]["height"] + 1, f"{label}: card fits vertically")

def canvas_checks(page, label, expected_width, expected_height):
    size = page.evaluate("""() => {
      const canvas = document.querySelector('#signal-sphere-canvas');
      const mount = document.querySelector('[data-signal-sphere]');
      const rect = mount.getBoundingClientRect();
      return {width: canvas.width, height: canvas.height, cssWidth: rect.width, cssHeight: rect.height};
    }""")
    check(abs(size["cssWidth"] - expected_width) < 2, f"{label}: mount width fills viewport")
    check(abs(size["cssHeight"] - expected_height) < 2, f"{label}: mount height fills viewport")
    check(abs(size["width"] - expected_width * 2) <= 2, f"{label}: backing store respects DPR cap")
    check(abs(size["height"] - expected_height * 2) <= 2, f"{label}: backing store height respects DPR cap")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])

    # Desktop: motion, hover card, click-through, rotation slow-down.
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(f"desktop: {e}"))
    open_home(page)
    check(page.evaluate("() => document.querySelector('.scene-hero').classList.contains('is-active')"),
          "desktop: hero scene is active")
    canvas_checks(page, "desktop", 1440, 900)

    angle_a = page.evaluate("() => window.__signalSphere.angle()")
    page.wait_for_timeout(600)
    angle_b = page.evaluate("() => window.__signalSphere.angle()")
    check(angle_b - angle_a > 0.03, "desktop: sphere rotates on its own")

    point = wait_for_point(page)
    check(point is not None, "desktop: a front-facing project node appears")
    if point:
        state = hover_point(page, point, 0.7)
        card_checks(state, point["project"], "desktop hover")
        check(state["speed"] < 0.5, f"desktop: hover eases rotation speed (got {state['speed']:.2f})")

        page.mouse.move(40, 40)
        page.wait_for_timeout(700)
        idle = page.evaluate("() => ({angle: window.__signalSphere.angle(), speed: window.__signalSphere.speed(), hovered: window.__signalSphere.hovered()})")
        check(idle["hovered"] == -1, "desktop: moving away clears the hover")
        check(idle["speed"] > 0.7, "desktop: rotation speeds back up after hover")

        point = wait_for_point(page)
        if point:
            state = hover_point(page, point, 0.35)
            click_point = front_point(page, -2, state["hovered"]) or point
            with context.expect_page() as popup_info:
                page.mouse.click(click_point["x"], click_point["y"])
            popup = popup_info.value
            popup.wait_for_load_state("domcontentloaded")
            check(PROJECTS[click_point["project"]][1] in popup.url,
                  f"desktop: click opens {PROJECTS[click_point['project']][1]}, got {popup.url}")
            popup.close()
    context.close()

    # Reduced motion: no auto rotation, card still available.
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(f"reduced: {e}"))
    open_home(page)
    check(page.evaluate("() => window.__signalSphere.speed() === 0"), "reduced: sphere starts stopped")
    angle_a = page.evaluate("() => window.__signalSphere.angle()")
    page.wait_for_timeout(700)
    angle_b = page.evaluate("() => window.__signalSphere.angle()")
    check(abs(angle_b - angle_a) < 0.001, "reduced: sphere does not auto-rotate")
    point = wait_for_point(page, min_z=0.05)
    check(point is not None, "reduced: a front-facing project node appears")
    if point:
        state = hover_point(page, point, 0.4)
        card_checks(state, point["project"], "reduced hover")
    context.close()

    # Mobile: DPR cap at 2, first tap previews, second tap opens.
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=3,
        has_touch=True, is_mobile=True)
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(f"mobile: {e}"))
    open_home(page, mobile=True)
    check(page.evaluate("() => window.__signalSphere.speed() > 0"), "mobile: sphere rotates")
    canvas_checks(page, "mobile", 390, 844)
    check(page.evaluate("() => window.devicePixelRatio >= 3"), "mobile: test runs at DPR above the cap")

    point = wait_for_point(page)
    check(point is not None, "mobile: a front-facing project node appears")
    if point:
        page.touchscreen.tap(point["x"], point["y"])
        page.wait_for_timeout(300)
        state = page.evaluate("""() => {
          const card = document.querySelector('.signal-sphere__card');
          return {visible: card.classList.contains('is-visible'),
                  name: card.querySelector('.signal-sphere__name').textContent.trim(),
                  hovered: window.__signalSphere.hovered()};
        }""")
        check(state["visible"], "mobile: first tap shows the card")
        check(state["name"] == PROJECTS[point["project"]][0], "mobile: card shows the tapped project")
        check(state["hovered"] >= 0, "mobile: tap selects a project node")

        point = front_point(page, -2, state["hovered"]) or point
        with context.expect_page() as popup_info:
            page.touchscreen.tap(point["x"], point["y"])
        popup = popup_info.value
        popup.wait_for_load_state("domcontentloaded")
        check(PROJECTS[point["project"]][1] in popup.url, "mobile: second tap opens the project")
        popup.close()
    context.close()
    browser.close()

assert not errors, f"Browser errors: {errors}"
print(f"PASS signal sphere: {checks} assertions; no browser exceptions")
