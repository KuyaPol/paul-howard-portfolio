"""Capture and check the Phase 4.6.1 desktop journal layout from public/."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "screenshots" / "phase46.1" / "after"
OUT.mkdir(parents=True, exist_ok=True)
PHASE51_OUT = ROOT / "screenshots" / "phase51" / "after"
PHASE51_OUT.mkdir(parents=True, exist_ok=True)
PHASE52_OUT = ROOT / "screenshots" / "phase52"
PHASE52_OUT.mkdir(parents=True, exist_ok=True)


class Quiet(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "public"), **kwargs)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
checks = 0


def check(value, label):
    global checks
    checks += 1
    if not value:
        raise AssertionError(label)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
    for width, height in [(1024, 768), (1440, 900), (1920, 1080)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(base + "/journal/#evt-371d746e2447fd", wait_until="networkidle")
        page.wait_for_function("() => document.querySelector('#record-title')?.textContent.includes('Interactive timeline prototype')")
        header = page.locator('.site-header').bounding_box()
        switch = page.locator('.journal-switch').bounding_box()
        check(switch['y'] >= header['height'] - 1,
              f"{width}x{height}: direct event view switch clears fixed header")
        check(switch['y'] + switch['height'] <= height,
              f"{width}x{height}: direct event view switch stays in viewport")
        switch_clear = page.evaluate("""() => {
          const r = document.querySelector('.journal-switch').getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return !!hit?.closest('.journal-switch');
        }""")
        check(switch_clear, f"{width}x{height}: view switch is not covered")
        card = page.locator("#activity").bounding_box()
        label = page.evaluate("""async () => {
          const stage = document.querySelector('#dial').getBoundingClientRect();
          const card = document.querySelector('#activity').getBoundingClientRect();
          const records = (await fetch('../data/journal-records.json').then(r => r.json())).records
            .sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
          const index = records.findIndex(record => record.id === location.hash.slice(1));
          const angle = -.105, r = 17.1, width = 1320 * .0114, height = 94 * .0114;
          const targetY = innerWidth <= 720 ? -2.5 : innerHeight <= 800 ? -6.5 : -4.65;
          const focal = stage.height / 2 / Math.tan(21 * Math.PI / 180);
          const corners = [[r, -height / 2], [r + width, -height / 2],
            [r + width, height / 2], [r, height / 2]].map(([u, v]) => {
              const x = -18.5 + Math.cos(angle) * u - Math.sin(angle) * v;
              const y = Math.sin(angle) * u + Math.cos(angle) * v;
              const z = .015;
              const depth = 17.6 + .68 * (y - targetY) - .7332 * z;
              return {
                x: stage.left + stage.width / 2 + x * focal / depth,
                y: stage.top + stage.height / 2 - (((y - targetY) * .7332 + z * .68) * focal / depth)
              };
            });
          return {
            index,
            box: {left: Math.min(...corners.map(p => p.x)), right: Math.max(...corners.map(p => p.x)),
              top: Math.min(...corners.map(p => p.y)), bottom: Math.max(...corners.map(p => p.y))},
            card: {left: card.left, right: card.right, top: card.top, bottom: card.bottom}
          };
        }""")
        check(label['index'] >= 0, f"{width}x{height}: selected event exists in the approved record set")
        horizontal_overlap = label['box']['left'] < label['card']['right'] and label['box']['right'] > label['card']['left']
        label_clear = (not horizontal_overlap or label['box']['bottom'] + 8 <= label['card']['top']
                       or label['box']['top'] >= label['card']['bottom'] + 8)
        check(label_clear,
              f"{width}x{height}: projected active dial label clears card by 8px "
              f"(label bottom {label['box']['bottom']:.1f}px, card top {label['card']['top']:.1f}px)")
        check(page.locator("#record-title").is_visible(), f"{width}x{height}: selected title remains visible in detail card")
        switch_button = page.get_by_role("button", name="Chronological list")
        timeline_button = page.get_by_role("button", name="Interactive timeline")
        check(switch_button.count() == 1 and timeline_button.count() == 1
              and switch_button.evaluate("e => e.tabIndex === 0")
              and timeline_button.evaluate("e => e.tabIndex === 0"),
              f"{width}x{height}: chronological view switch is a keyboard-focusable button")
        switch_button.focus()
        page.keyboard.press("Enter")
        check(page.locator('#list-view').is_visible(), f"{width}x{height}: Enter opens chronological list")
        timeline_button.focus()
        page.keyboard.press("Enter")
        check(page.locator('#timeline-view').is_visible(), f"{width}x{height}: Enter returns to interactive timeline")
        if width in (1024, 1440):
            page.screenshot(path=str(PHASE51_OUT / f"journal-{width}x{height}-direct.png"))
            page.screenshot(path=str(PHASE52_OUT / f"journal-{width}x{height}.png"))
        if width == 1024:
            check(card['y'] >= 430,
                  f"{width}x{height}: detail card clears the active dial note ({card['y']:.1f}px)")
            detail_height = page.locator('#record-content').evaluate('e => e.clientHeight')
            check(detail_height >= 100,
                  f"{width}x{height}: selected detail has a practical reading area ({detail_height}px)")
            controls_visible = page.evaluate("""() => ['#chart', '#prev', '#pause', '#next'].every(selector => {
              const r = document.querySelector(selector).getBoundingClientRect();
              return r.top >= 0 && r.bottom <= innerHeight;
            })""")
            check(controls_visible,
                  f"{width}x{height}: chart and playback controls stay in the viewport")
            check(card['y'] + card['height'] <= height + 1,
                  f"{width}x{height}: complete detail card stays within viewport")
        page.screenshot(path=str(OUT / f"journal-{width}x{height}.png"))
        page.close()

    long_page = browser.new_page(viewport={"width": 1440, "height": 900})
    long_page.goto(base + "/journal/#evt-f1a221eb05271c", wait_until="networkidle")
    long_page.wait_for_function("() => document.querySelector('#record-title')?.textContent.includes('School project archive')")
    check(long_page.locator("#record-content").evaluate("e => e.scrollHeight > e.clientHeight"),
          "long selected entry remains in a scrollable detail region")
    check(long_page.locator("#chart").is_visible() and long_page.locator("#pause").is_visible(),
          "long selected entry leaves weekly chart and playback controls visible")
    long_page.screenshot(path=str(OUT / "journal-1440x900-long-selected.png"))
    long_page.locator("#record-content").evaluate("e => e.scrollTop = e.scrollHeight")
    long_page.screenshot(path=str(OUT / "journal-1440x900-long-selected-scrolled.png"))
    browser.close()

server.shutdown()
print(f"PASS {checks} Phase 4.6.1 journal layout checks; screenshots: {OUT}")
