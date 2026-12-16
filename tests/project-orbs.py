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
projects = ["browser", "voice", "experiments", "serein"]
errors = []
checks = 0

def check(value, label):
    global checks
    assert value, label
    checks += 1

def home(page):
    page.goto(base)
    page.wait_for_load_state("networkidle")
    page.wait_for_selector(".project-orb")
    page.wait_for_timeout(800)

def center(link):
    box = link.bounding_box()
    if box is None:
        link.wait_for(state="visible", timeout=5000)
        box = link.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

def follow(page, key, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end and "/projects/" not in page.url:
        page.mouse.move(*center(page.locator(f'[data-project="{key}"]')))
        page.wait_for_timeout(40)

def rotation(page):
    return page.evaluate("() => window.__prototypeSceneStats.hero.sphere.rotation.y")

def spin(page, seconds):
    before = rotation(page)
    page.wait_for_timeout(int(seconds * 1000))
    return abs(rotation(page) - before)

def spin_follow(page, key, seconds):
    selector = f'[data-project="{key}"]'
    end = time.monotonic() + seconds
    last = rotation(page)
    total = 0.0
    while time.monotonic() < end:
        page.mouse.move(*center(page.locator(selector)))
        page.wait_for_timeout(35)
        current = rotation(page)
        total += abs(current - last)
        last = current
    return total

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
    for mobile, reduced, tablet in [(False, False, False), (False, True, False), (True, False, False), (False, False, True)]:
        if os.environ.get("ORBS_MOBILE_ONLY") and not mobile:
            continue
        context = browser.new_context(
            viewport={"width": 390 if mobile else 768 if tablet else 1440, "height": 844 if mobile else 1024 if tablet else 900},
            has_touch=mobile, is_mobile=mobile,
            reduced_motion="reduce" if reduced else "no-preference")
        context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        if not mobile and not reduced and not tablet:
            home(page)
            check(page.evaluate("() => window.__prototypeSceneStats.hero.blipCount") >= 60, "radar blips built")
            check(page.evaluate("() => window.__prototypeSceneStats.hero.projectNodeCount") == 4, "four project nodes")
            page.mouse.move(5, 5)
            page.wait_for_timeout(400)
            baseline = spin(page, 0.4)
            follow(page, "browser", .35)
            check(page.locator(".orb-preview").get_attribute("aria-hidden") == "false", "hover before slowdown")
            page.wait_for_timeout(250)
            slowed = spin_follow(page, "browser", 0.4)
            check(slowed < baseline * 0.42, f"hover rotation slowdown {baseline:.4f} -> {slowed:.4f}")
            page.mouse.move(5, 5)
            page.wait_for_timeout(700)
            restored = spin(page, 0.4)
            check(restored > baseline * 0.7, f"rotation restored {restored:.4f}")
            page.click('.hero-actions a[href="#scene-work"]')
            page.wait_for_timeout(1200)
            check(page.locator(".project-orbs").is_hidden(), "orbs hidden off hero")
        for key in projects:
            home(page)
            link = page.locator(f'[data-project="{key}"]')
            target = link.get_attribute("href")
            if mobile:
                page.touchscreen.tap(*center(link))
                page.wait_for_timeout(200)
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "false", f"{key} tap preview")
                page.wait_for_timeout(3100)
                check("/projects/" not in page.url, f"{key} no mobile dwell")
                page.touchscreen.tap(10, 10)
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "true", f"{key} outside cancellation")
                page.touchscreen.tap(*center(link))
                page.touchscreen.tap(*center(link))
            else:
                follow(page, key, .35)
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "false", f"{key} hover")
                check(page.locator(".orb-preview img").evaluate("(e)=>e.complete && e.naturalWidth>0"), f"{key} screenshot")
                accent = {"serein": "rgb(34, 211, 238)", "experiments": "rgb(167, 139, 250)", "browser": "rgb(56, 189, 248)", "voice": "rgb(196, 242, 90)"}[key]
                check(page.locator(".orb-preview").evaluate("e=>getComputedStyle(e).borderTopColor") == accent, f"{key} preview accent")
                box = page.locator(".orb-preview").bounding_box()
                check(box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= 1440, f"{key} viewport")
                follow(page, key, .25)
                intro_box = page.locator(".orb-preview").bounding_box()
                progress = page.locator(".orb-preview__progress i").evaluate("e=>getComputedStyle(e).transform")
                follow(page, key, .75)
                settled_box = page.locator(".orb-preview").bounding_box()
                check(abs(intro_box["width"] - settled_box["width"]) < 0.5 and abs(intro_box["height"] - settled_box["height"]) < 0.5, f"{key} stable preview dimensions")
                check(progress != page.locator(".orb-preview__progress i").evaluate("e=>getComputedStyle(e).transform"), f"{key} independent progress animation")
                page.mouse.move(5, 5)
                page.wait_for_timeout(3100)
                check("/projects/" not in page.url, f"{key} leave cancellation: {page.url}")
                link.focus()
                page.wait_for_timeout(3100)
                check("/projects/" not in page.url, f"{key} keyboard no auto-open")
                check(page.locator(".orb-preview").get_attribute("data-mode") == "keyboard", f"{key} keyboard preview")
                page.keyboard.press("Escape")
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "true", f"{key} Escape")
                page.keyboard.press("Enter")
            page.wait_for_url(target)
            check(page.url == target, f"{key} navigation")
            if not mobile:
                home(page)
                follow(page, key, 3.5)
                page.wait_for_url(target)
                check(page.url == target, f"{key} dwell navigation")
                home(page)
                page.mouse.click(*center(page.locator(f'[data-project="{key}"]')))
                page.wait_for_url(target)
                check(page.url == target, f"{key} immediate click")
        print("PASS", "mobile" if mobile else "tablet" if tablet else "reduced-motion" if reduced else "WebGL", "all four projects")
        context.close()
    browser.close()
server.shutdown()
check(not errors, f"Browser errors: {errors}")
print(f"PASS {checks} assertions; no browser exceptions")
