"""Phase 4.3 catalogue + Signal Sphere discoverability checks.
Run: python tests/phase43-catalogue.py"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import os
import re
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("SITE_ROOT", Path(__file__).resolve().parents[1]))
os.chdir(ROOT)
SHOTS = ROOT / "screenshots" / "phase43" / "after"
SHOTS.mkdir(parents=True, exist_ok=True)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
checks = 0
errors = []


def check(value, label):
    global checks
    assert value, label
    checks += 1


def resolve_local(source: Path, href: str):
    parts = urlsplit(href)
    if parts.scheme or parts.netloc or href.startswith("mailto:"):
        return None, None
    target = (source.parent / parts.path).resolve() if parts.path else source.resolve()
    return target, parts.fragment


# 1) Static catalogue completeness and link/fragment integrity.
catalogue = (ROOT / "work/index.html").read_text(encoding="utf-8")
tracks = re.findall(r'id="track-(\d+)"', catalogue)
check(sorted(tracks) == [f"{i:02d}" for i in range(1, 18)], f"all 17 tracks once: {tracks}")
check(len(re.findall(r'<article class="cat-card', catalogue)) == 16, "16 project cards + 1 metadata entry")
for name in ["Café Common Ground", "Browser Tracker", "PC Tracker", "SojiBot", "SEREIN",
             "SEREIN Office", "Live Voice to Text", "LIGHTS ON", "AMBIENT",
             "TradingView Journal Analysis", "Trading Journal Web 2.0", "Scoreboard",
             "Grade 12 Homeroom System", "Portfolio", "Interactive Experiments",
             "Beyond the Portfolio", "GitHub profile history"]:
    check(name in catalogue, f"catalogue includes {name}")
check('id="track-03"' in catalogue and "featured deferred" in catalogue, "PC Tracker deferred")
check('id="track-04"' in catalogue and "featured deferred" in catalogue, "SojiBot deferred")
check('id="track-17"' in catalogue and "Journal metadata — not a project card" in catalogue,
      "Track 17 separated as journal metadata")
for status in ["Flagship / ongoing development", "Selected work / source-verified",
               "Catalogue / featured deferred", "On hold", "Archived", "Experimental Lab"]:
    check(status in catalogue, f"status label present: {status}")

for file in [ROOT / "work/index.html", ROOT / "index.html",
             ROOT / "projects/cafe.html", ROOT / "journal/index.html"]:
    text = file.read_text(encoding="utf-8")
    for href in re.findall(r'(?:href|src)="([^"]+)"', text):
        target, fragment = resolve_local(file, href)
        if target is None:
            continue
        check(target.exists(), f"{file.name}: {href} exists")
        if fragment and target.suffix == ".html":
            check(f'id="{fragment}"' in target.read_text(encoding="utf-8"),
                  f"{file.name}: {href} fragment exists")
check("evt-0cd0f604c8d65b" not in "\n".join(
    p.read_text(encoding="utf-8") for p in ROOT.rglob("*.html")), "no invalid Dec 23 CCG anchor")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
    viewports = [(1440, 900), (768, 1024), (414, 896), (390, 844), (375, 667), (320, 568)]
    for width, height in viewports:
        context = browser.new_context(viewport={"width": width, "height": height},
                                      has_touch=width <= 760, is_mobile=width <= 760)
        context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base, wait_until="networkidle")
        page.wait_for_timeout(700)
        state = page.evaluate("""() => {
          const rect = e => {const b=e.getBoundingClientRect();return {x:b.left,y:b.top,w:b.width,h:b.height,r:b.right,b:b.bottom}};
          const intersect = (a,b) => Math.max(0, Math.min(a.r,b.r)-Math.max(a.x,b.x)) * Math.max(0, Math.min(a.b,b.b)-Math.max(a.y,b.y));
          const cta = [...document.querySelectorAll('.hero-actions a')];
          const orbs = [...document.querySelectorAll('.project-orb')];
          const dock = document.querySelector('.project-orbs').classList.contains('is-docked');
          return {
            overflow: document.documentElement.scrollWidth - innerWidth,
            dock,
            orbCount: orbs.length,
            orbsVisible: orbs.every(e => !e.hidden && e.getBoundingClientRect().width >= 44 && e.getBoundingClientRect().height >= 44),
            ctaOverlap: orbs.reduce((sum,e) => sum + cta.reduce((s,c) => s + intersect(rect(e), rect(c)), 0), 0),
            ctaHit: cta.every(c => {const r=rect(c); return c.contains(document.elementFromPoint(r.x+r.w/2, r.y+r.h/2))}),
            eyebrowTop: document.querySelector('.eyebrow').getBoundingClientRect().top,
            ctaBottom: Math.max(...cta.map(c => c.getBoundingClientRect().bottom)),
            switchHref: document.querySelector('.scene-work .browse-switch a[href="work/index.html"]')?.getAttribute('href')
          };
        }""")
        check(state["overflow"] <= 1, f"{width}x{height} no horizontal overflow ({state['overflow']})")
        check(state["orbCount"] == 5 and state["orbsVisible"], f"{width}x{height} five visible project nodes")
        check(state["ctaOverlap"] == 0, f"{width}x{height} zero orb/CTA overlap")
        check(state["ctaHit"], f"{width}x{height} CTA controls receive pointer events")
        check(state["dock"] == (width <= 760), f"{width}x{height} node mode {'docked' if width <= 760 else 'overlay'}")
        check(state["switchHref"] == "work/index.html", f"{width}x{height} catalogue switch present")
        if (width, height) == (320, 568):
            check(state["eyebrowTop"] >= 76, f"320x568 eyebrow top {state['eyebrowTop']:.1f}")
            check(state["ctaBottom"] <= 568, f"320x568 last CTA bottom {state['ctaBottom']:.1f}")
        page.screenshot(path=str(SHOTS / f"{width}-hero.png"))
        page.locator('.hero-actions a[href="#scene-work"]').click()
        page.wait_for_timeout(900)
        check(page.locator("#scene-work.is-active").count() == 1, f"{width} View projects opens Work")
        page.screenshot(path=str(SHOTS / f"{width}-work.png"))
        page.locator("#scene-work .browse-switch a[href='work/index.html']").click()
        page.wait_for_url("**/work/index.html")
        check(page.locator(".cat-card[id^='track-']").count() == 16, f"{width} catalogue 16 project cards")
        check(page.locator(".cat-header .cat-switch a[href='../index.html#scene-hero']").count() == 1,
              f"{width} sphere switch present")
        check(page.evaluate("() => document.documentElement.scrollWidth - innerWidth") <= 1,
              f"{width} catalogue no horizontal overflow")
        page.screenshot(path=str(SHOTS / f"{width}-catalogue.png"), full_page=(width >= 1440))
        page.locator(".cat-switch a[href='../index.html#scene-hero']").click()
        page.wait_for_url("**/index.html#scene-hero")
        check(page.locator("#scene-hero.is-active").count() == 1, f"{width} returned to Signal Sphere")
        context.close()

    # 2) Touch activation of all five docked nodes.
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    for key in ["cafe", "browser", "voice", "experiments", "serein"]:
        page.goto(base, wait_until="networkidle")
        link = page.locator(f'[data-project="{key}"]')
        destination = link.get_attribute("href")
        b = link.bounding_box()
        page.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        page.wait_for_url(destination)
        check(page.url == destination, f"touch dock {key} immediate navigation")
    context.close()

    # 3) Keyboard navigation of the docked nodes and mode switch.
    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.goto(base, wait_until="networkidle")
    page.locator('[data-project="cafe"]').focus()
    check(page.evaluate("() => document.activeElement.dataset.project") == "cafe", "dock keyboard focus")
    page.keyboard.press("ArrowDown")
    check(page.evaluate("() => document.activeElement.dataset.project") == "browser", "dock arrow navigation")
    target = page.evaluate("() => document.activeElement.href")
    page.keyboard.press("Enter")
    page.wait_for_url(target)
    check(page.url == target, "dock Enter immediate navigation")
    page.goto(base + "/work/index.html", wait_until="networkidle")
    switch = page.locator(".cat-switch a[href='../index.html#scene-hero']")
    switch.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/index.html#scene-hero")
    check(page.locator("#scene-hero.is-active").count() == 1, "keyboard sphere switch")
    context.close()

    # 4) Reduced motion and forced no-WebGL desktop fallback.
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    context.add_init_script('localStorage.setItem("ph:visitor-tour:v1", JSON.stringify({version:1,status:"skipped",step:0}))')
    page = context.new_page()
    page.goto(base, wait_until="networkidle")
    check(page.locator(".project-orb:not([hidden])").count() == 5, "reduced-motion five nodes")
    page.locator('[data-project="serein"]').click()
    page.wait_for_url("**/projects/serein.html*")
    check("/projects/serein.html" in page.url, "reduced-motion node click")
    context.close()

    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_init_script("""(() => {
      const getContext = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(type, ...args) {
        if (String(type).startsWith('webgl')) return null;
        return getContext.call(this, type, ...args);
      };
      localStorage.setItem('ph:visitor-tour:v1', JSON.stringify({version:1,status:'skipped',step:0}));
    })();""")
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base, wait_until="networkidle")
    page.wait_for_timeout(600)
    check(page.evaluate("() => document.documentElement.classList.contains('no-webgl')"), "no-WebGL class applied")
    check(page.locator(".project-orb:not([hidden])").count() == 5, "no-WebGL five visible fallback nodes")
    state = page.evaluate("""() => {
      const cta = [...document.querySelectorAll('.hero-actions a')].map(e => e.getBoundingClientRect());
      const orbs = [...document.querySelectorAll('.project-orb:not([hidden])')].map(e => e.getBoundingClientRect());
      return orbs.reduce((sum,a) => sum + cta.reduce((s,b) =>
        s + Math.max(0, Math.min(a.right,b.right)-Math.max(a.left,b.left)) *
            Math.max(0, Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)), 0), 0);
    }""")
    check(state == 0, "no-WebGL zero CTA overlap")
    page.screenshot(path=str(SHOTS / "1440-no-webgl.png"))
    context.close()

    browser.close()
server.shutdown()
check(not errors, f"Browser errors: {errors}")
print(f"PASS {checks} assertions; no browser exceptions")
