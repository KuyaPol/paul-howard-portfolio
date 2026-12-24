"""Phase 4.1 project-node interaction checks. Run: python tests/project-orbs.py"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

os.chdir(Path(os.environ.get("SITE_ROOT", Path(__file__).resolve().parents[1])))

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
projects = ["cafe", "browser", "voice", "experiments", "serein"]
accents = {
    "cafe": "rgb(199, 243, 107)",
    "browser": "rgb(56, 189, 248)",
    "voice": "rgb(196, 242, 90)",
    "experiments": "rgb(167, 139, 250)",
    "serein": "rgb(34, 211, 238)",
}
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

def hover_preview(page, key):
    page.mouse.move(*center(page.locator(f'[data-project="{key}"]')))
    page.wait_for_function("() => document.querySelector('.orb-preview')?.getAttribute('aria-hidden') === 'false'")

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
            check(page.evaluate("() => window.__prototypeSceneStats.hero.projectNodeCount") == 5, "five project nodes")
            cafe_href = page.locator('[data-project="cafe"]').get_attribute("href")
            check("projects/cafe.html" in cafe_href, f"flagship destination {cafe_href}")
            home_url = page.url
            hover_preview(page, "cafe")
            check(page.locator(".orb-preview").get_attribute("data-mode") == "hover", "pointer hover opens optional preview")
            check(page.url == home_url, "preview does not navigate before activation")
            check(page.evaluate("window.__prototypeSceneStats.hero.hoverTarget") == 1, "hover requests sphere rotation slowdown")
            page.mouse.move(5, 5)
            page.wait_for_function("window.__prototypeSceneStats.hero.hoverTarget === 0")
            check(page.evaluate("window.__prototypeSceneStats.hero.hoverTarget") == 0, "leaving preview restores sphere rotation target")
            page.locator('[data-project="cafe"]').focus()
            check(page.locator(".orb-preview").get_attribute("data-mode") == "keyboard", "keyboard focus opens preview")
            page.click('.hero-actions a[href="#scene-work"]')
            page.wait_for_timeout(1200)
            check(page.locator(".project-orbs").is_hidden(), "orbs hidden off hero")
        for key in projects:
            home(page)
            home_url = page.url
            link = page.locator(f'[data-project="{key}"]')
            target = link.get_attribute("href")
            if mobile:
                page.touchscreen.tap(*center(link))
                page.wait_for_url(target)
                check(page.url == target, f"{key} immediate tap navigation")
            else:
                hover_preview(page, key)
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "false", f"{key} hover preview")
                page.wait_for_function("(el)=>el.complete && el.naturalWidth>0", arg=page.locator(".orb-preview img").element_handle(), timeout=3000)
                check(page.locator(".orb-preview img").evaluate("(e)=>e.complete && e.naturalWidth>0"), f"{key} screenshot")
                check(page.locator(".orb-preview").evaluate("e=>getComputedStyle(e).borderTopColor") == accents[key], f"{key} preview accent")
                box = page.locator(".orb-preview").bounding_box()
                check(box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= (768 if tablet else 1440), f"{key} viewport")
                page.mouse.move(5, 5)
                check(page.url == home_url, f"{key} preview does not navigate before activation")
                link.focus()
                check(page.locator(".orb-preview").get_attribute("data-mode") == "keyboard", f"{key} keyboard preview")
                page.keyboard.press("Escape")
                check(page.locator(".orb-preview").get_attribute("aria-hidden") == "true", f"{key} Escape")
                page.keyboard.press("Enter")
                page.wait_for_url(target)
                check(page.url == target, f"{key} immediate Enter navigation")
                home(page)
                page.mouse.click(*center(page.locator(f'[data-project="{key}"]')))
                page.wait_for_url(target)
                check(page.url == target, f"{key} immediate click")
        print("PASS", "mobile" if mobile else "tablet" if tablet else "reduced-motion" if reduced else "WebGL", "all five projects")
        context.close()
    browser.close()
server.shutdown()
check(not errors, f"Browser errors: {errors}")
print(f"PASS {checks} assertions; no browser exceptions")
