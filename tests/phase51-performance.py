"""Capture a cold, local Chromium journal-route performance sample."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'screenshots' / 'phase51'
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / 'public'), **kwargs)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = context.new_page()
    page.add_init_script("""window.__phase51LongTasks = [];
      new PerformanceObserver(list => window.__phase51LongTasks.push(
        ...list.getEntries().map(entry => Math.round(entry.duration))
      )).observe({type: 'longtask', buffered: true});""")
    cdp = context.new_cdp_session(page)
    cdp.send('Network.enable')
    cdp.send('Network.setCacheDisabled', {'cacheDisabled': True})
    failed = []
    page.on('requestfailed', lambda request: failed.append(request.url))
    start = time.perf_counter()
    response = page.goto(base + '/journal/', wait_until='domcontentloaded', timeout=30000)
    page.wait_for_timeout(900)
    metrics = page.evaluate("""() => {
      const nav = performance.getEntriesByType('navigation')[0];
      const resources = performance.getEntriesByType('resource');
      return {
        dclMs: Math.round(nav.domContentLoadedEventEnd),
        loadMs: Math.round(nav.loadEventEnd),
        transferredBytes: resources.reduce((sum, item) => sum + item.transferSize, 0),
        resources: resources.map(item => ({
          path: new URL(item.name).pathname,
          bytes: item.transferSize,
          durationMs: Math.round(item.duration)
        })).filter(item => item.bytes).sort((a, b) => b.bytes - a.bytes),
        longTasksMs: window.__phase51LongTasks
      };
    }""")
    metrics['status'] = response.status if response else None
    metrics['wallMs'] = round((time.perf_counter() - start) * 1000)
    metrics['failedRequests'] = failed
    metrics['browser'] = 'Playwright Chromium; local static server; cold cache'
    loaded_paths = {resource['path'] for resource in metrics['resources']}
    if any(path.endswith('/three.core.js') or path.endswith('/three.module.js')
           for path in loaded_paths):
        raise AssertionError(f'raw Three.js modules bypassed the optimized bundle: {loaded_paths}')
    if response is None or response.status != 200 or failed:
        raise AssertionError(f'journal load failed: status={metrics["status"]} requests={failed}')
    (OUT / 'performance-after.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    browser.close()

server.shutdown()
server.server_close()
print(f"PASS Phase 5.1 performance sample: {metrics['transferredBytes']} bytes; "
      f"long tasks {metrics['longTasksMs']}; saved {OUT / 'performance-after.json'}")
