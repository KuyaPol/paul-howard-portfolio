"""Bounded Phase 6.0 WebGL/canvas interaction and renderer-init race checks."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import json
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'screenshots' / 'phase60'
OUT.mkdir(parents=True, exist_ok=True)
RUN = sys.argv[1] if len(sys.argv) > 1 else 'before'


class Quiet(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / 'public'), **kwargs)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}'
init = """window.__phase60Input = [];
  window.__phase60LongTasks = [];
  new PerformanceObserver(list => window.__phase60Input.push(...list.getEntries().map(e => ({
    name: e.name, startTime: e.startTime, processingStart: e.processingStart,
    processingEnd: e.processingEnd, duration: e.duration
  })))).observe({type: 'event', buffered: true, durationThreshold: 0});
  new PerformanceObserver(list => window.__phase60LongTasks.push(
    ...list.getEntries().map(e => Math.round(e.duration))
  )).observe({type: 'longtask', buffered: true});"""


def input_since(page, before, name):
    entries = page.evaluate('(n) => window.__phase60Input.slice(n)', before)
    clicks = [e for e in entries if e['name'] == 'click']
    latest = clicks[-1] if clicks else None
    return {
        'action': name,
        'eventLatencyMs': round(latest['processingStart'] - latest['startTime'], 1) if latest else None,
        'processingMs': round(latest['processingEnd'] - latest['processingStart'], 1) if latest else None,
        'eventObserved': latest is not None,
    }


def click(page, selector, label):
    before = page.evaluate('window.__phase60Input.length')
    t0 = perf_counter()
    page.locator(selector).click(timeout=15000)
    wall = round((perf_counter() - t0) * 1000, 1)
    page.wait_for_timeout(60)
    result = input_since(page, before, label)
    result['playwrightWallMs'] = wall
    return result


results = {'run': RUN, 'modes': {}, 'race': {}}
with sync_playwright() as p:
    cases = [
        ('accelerated', p.chromium.launch(headless=False), {'width': 1440, 'height': 900}, 'three'),
        ('forcedNoWebGL', p.chromium.launch(headless=True, args=['--disable-webgl']), {'width': 1440, 'height': 900}, 'flat'),
        ('mobileEmulation', p.chromium.launch(headless=True, args=['--enable-unsafe-swiftshader']), {'width': 390, 'height': 844}, 'flat'),
    ]
    for name, browser, viewport, expected_mode in cases:
        runs = []
        for _ in range(1):
            context = browser.new_context(viewport=viewport)
            page = context.new_page()
            page.add_init_script(init)
            page.goto(base + '/journal/', wait_until='domcontentloaded')
            page.wait_for_function(
                f"window.__journalTimelineStats?.mode === '{expected_mode}' && window.__journalTimelineStats.renderCount > 0",
                timeout=30000)
            initial = page.locator('#card-index').inner_text()
            interactions = []
            interactions.append(click(page, '#prev', 'previous-record-selection'))
            check = page.locator('#card-index').inner_text()
            if check == initial:
                raise AssertionError(f'{name}: previous-record selection did not change the entry')

            if name != 'mobileEmulation':
                stage = page.locator('#dial').bounding_box()
                x, y = stage['x'] + stage['width'] * .58, stage['y'] + stage['height'] * .46
                input_before = page.evaluate('window.__phase60Input.length')
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x - 112, y + 4, steps=5)
                page.mouse.up()
                page.wait_for_timeout(120)
                pointer_entries = page.evaluate('(n) => window.__phase60Input.slice(n)', input_before)
                interactions.append({
                    'action': 'dial-drag',
                    'pointerEventCount': sum(1 for e in pointer_entries if e['name'].startswith('pointer')),
                    'playwrightWallMs': None,
                })
                if page.locator('#card-index').inner_text() == check:
                    raise AssertionError(f'{name}: dragging the dial did not select another entry')

            prior = page.locator('#card-index').inner_text()
            interactions.append(click(page, '#pause', 'start-playback'))
            page.wait_for_function("prior => document.querySelector('#card-index').textContent !== prior",
                                   arg=prior, timeout=5000)
            interactions.append(click(page, '#pause', 'pause-playback'))
            if page.locator('#pause').get_attribute('aria-label') != 'Play timeline':
                raise AssertionError(f'{name}: playback did not pause')

            interactions.append(click(page, '.jt-view[data-view="list"]', 'switch-to-list'))
            page.wait_for_function("!document.querySelector('#list-view').hidden")
            interactions.append(click(page, '.jt-view[data-view="timeline"]', 'switch-to-timeline'))
            page.wait_for_function("!document.querySelector('#timeline-view').hidden")
            if page.evaluate('window.__journalTimelineStats.mode') != expected_mode:
                raise AssertionError(f'{name}: view switch lost renderer mode')
            if page.locator('#dial canvas').count() != 1:
                raise AssertionError(f'{name}: expected exactly one timeline canvas')

            runs.append({
                'longTasksMs': page.evaluate('window.__phase60LongTasks'),
                'largestLongTaskMs': page.evaluate('Math.max(0, ...window.__phase60LongTasks)'),
                'interactions': interactions,
                'stats': page.evaluate('window.__journalTimelineStats'),
            })
            context.close()
        browser.close()
        results['modes'][name] = runs

    # Hold font loading to exercise leaving the timeline while renderer setup awaits.
    race_browser = p.chromium.launch(headless=True, args=['--enable-unsafe-swiftshader'])
    context = race_browser.new_context(viewport={'width': 1440, 'height': 900})
    page = context.new_page()
    page.add_init_script(init + """\n  const fontSet = document.fonts;
      const originalLoad = fontSet.load.bind(fontSet);
      Object.defineProperty(fontSet, 'load', {configurable:true, value:(...args) =>
        new Promise((resolve, reject) => setTimeout(() => originalLoad(...args).then(resolve, reject), 650))});""")
    page.goto(base + '/journal/', wait_until='domcontentloaded')
    page.wait_for_function("!document.querySelector('.journal-controls').hidden")
    page.wait_for_function("window.__journalTimelineStats?.mode === 'pending'")
    page.locator('.jt-view[data-view="list"]').click()
    page.wait_for_timeout(900)
    pending_after_cancel = page.evaluate('window.__journalTimelineStats.mode')
    page.locator('.jt-view[data-view="timeline"]').click()
    try:
        page.wait_for_function("window.__journalTimelineStats?.mode === 'three' && window.__journalTimelineStats.renderCount > 0", timeout=15000)
        recovered = True
    except Exception:
        recovered = False
    results['race']['modeAfterLeavingDuringFontLoad'] = pending_after_cancel
    results['race']['recoveredAfterReturningToTimeline'] = recovered
    results['race']['canvasCount'] = page.locator('#dial canvas').count()
    context.close()
    race_browser.close()
    if not recovered or results['race']['canvasCount'] != 1:
        raise AssertionError(f"renderer initialization race left timeline unavailable: {results['race']}")

server.shutdown()
server.server_close()
(OUT / f'interaction-{RUN}.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
print(f"PASS Phase 6.0 interaction and renderer-race preflight ({RUN})")
print(json.dumps(results['race'], indent=2))
