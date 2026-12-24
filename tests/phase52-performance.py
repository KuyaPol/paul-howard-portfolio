"""Repeat journal cold-load checks and capture a Chromium main-thread trace."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter
import json

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'screenshots' / 'phase52'
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / 'public'), **kwargs)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}'
results = {'samples': [], 'modes': {}, 'hardwareAttempt': {}}
trace_events = []
trace_complete = False
INSTRUMENT = """window.__phase52LongTasks = [];
  window.__phase52Stages = {shaderCompileMs: 0, shaderCompileCalls: 0, linkProgramMs: 0,
    linkProgramCalls: 0, textureUploadMs: 0, textureUploadCalls: 0, canvasTextMs: 0, canvasTextCalls: 0};
  new PerformanceObserver(list => window.__phase52LongTasks.push(
    ...list.getEntries().map(entry => Math.round(entry.duration))
  )).observe({type: 'longtask', buffered: true});
  const timed = (proto, method, msKey, countKey) => {
    if (!proto || typeof proto[method] !== 'function') return;
    const original = proto[method];
    proto[method] = function(...args) {
      const start = performance.now();
      try { return original.apply(this, args); }
      finally { window.__phase52Stages[msKey] += performance.now() - start;
        window.__phase52Stages[countKey]++; }
    };
  };
  for (const proto of [window.WebGLRenderingContext?.prototype, window.WebGL2RenderingContext?.prototype]) {
    timed(proto, 'compileShader', 'shaderCompileMs', 'shaderCompileCalls');
    timed(proto, 'linkProgram', 'linkProgramMs', 'linkProgramCalls');
    timed(proto, 'texImage2D', 'textureUploadMs', 'textureUploadCalls');
    timed(proto, 'texSubImage2D', 'textureUploadMs', 'textureUploadCalls');
  }
  timed(window.CanvasRenderingContext2D?.prototype, 'fillText', 'canvasTextMs', 'canvasTextCalls');"""


def trace_data(message):
    trace_events.extend(message.get('value', []))


def trace_done(_message):
    global trace_complete
    trace_complete = True


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--enable-unsafe-swiftshader'])
    for sample_no in range(5):
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()
        page.add_init_script(INSTRUMENT)
        cdp = context.new_cdp_session(page)
        cdp.send('Network.enable')
        cdp.send('Network.setCacheDisabled', {'cacheDisabled': True})
        failed = []
        page.on('requestfailed', lambda request: failed.append(request.url))
        if sample_no == 0:
            cdp.on('Tracing.dataCollected', trace_data)
            cdp.on('Tracing.tracingComplete', trace_done)
            cdp.send('Tracing.start', {
                'categories': 'devtools.timeline,v8,loading,gpu,disabled-by-default-devtools.timeline,disabled-by-default-v8.cpu_profiler',
                'transferMode': 'ReportEvents',
                'options': 'record-continuously'
            })
        started = perf_counter()
        response = page.goto(base + '/journal/#evt-371d746e2447fd', wait_until='domcontentloaded', timeout=30000)
        page.wait_for_function("window.__journalTimelineStats?.mode === 'three' && window.__journalTimelineStats.renderCount > 0", timeout=30000)
        page.wait_for_timeout(300)
        metrics = page.evaluate("""() => {
          const nav = performance.getEntriesByType('navigation')[0];
          const resources = performance.getEntriesByType('resource');
          const canvas = document.querySelector('#dial canvas');
          let renderer = 'unknown';
          try {
            const gl = canvas?.getContext('webgl2') || canvas?.getContext('webgl');
            const ext = gl?.getExtension('WEBGL_debug_renderer_info');
            renderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'debug renderer unavailable';
          } catch (_) {}
          return {
            dclMs: Math.round(nav.domContentLoadedEventEnd),
            loadMs: Math.round(nav.loadEventEnd),
            transferredBytes: resources.reduce((sum, item) => sum + item.transferSize, 0),
            resources: resources.map(item => ({path: new URL(item.name).pathname,
              bytes: item.transferSize, durationMs: Math.round(item.duration)}))
              .filter(item => item.bytes).sort((a, b) => b.bytes - a.bytes),
            longTasksMs: window.__phase52LongTasks,
            stages: window.__phase52Stages,
            renderer,
            tier: window.__journalTimelineStats.tier,
            renderWidth: window.__journalTimelineStats.renderWidth
          };
        }""")
        metrics['status'] = response.status if response else None
        metrics['wallToFirstFrameMs'] = round((perf_counter() - started) * 1000)
        metrics['failedRequests'] = failed
        if not any('journal-three-' in resource['path'] for resource in metrics['resources']):
            raise AssertionError(f"sample {sample_no}: desktop timeline did not lazily load its renderer chunk")
        metrics['interactionsMs'] = []
        for selector in ['#prev', '#next', '#prev', '#next']:
            t0 = perf_counter()
            page.locator(selector).click()
            metrics['interactionsMs'].append(round((perf_counter() - t0) * 1000, 1))
        if response is None or response.status != 200 or failed:
            raise AssertionError(f"sample {sample_no}: route/request failure {failed}")
        if metrics['renderWidth'] > 2250:
            raise AssertionError(f"sample {sample_no}: render width exceeds 2250px")
        results['samples'].append(metrics)
        if sample_no == 0:
            cdp.send('Tracing.end')
            page.wait_for_timeout(1500)
            if not trace_complete:
                raise AssertionError('Chromium trace did not complete')
        context.close()
    cases = [
        ('list', '/journal/?view=list', {'width': 1440, 'height': 900}, []),
        ('mobile', '/journal/', {'width': 390, 'height': 844}, []),
    ]
    for name, path, viewport, init_scripts in cases:
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        for script in init_scripts:
            page.add_init_script(script)
        requests = []
        page.on('request', lambda request: requests.append(request.url))
        page.goto(base + path, wait_until='networkidle')
        page.wait_for_timeout(250)
        stats = page.evaluate('window.__journalTimelineStats')
        renderer_chunks = [url for url in requests if 'journal-three-' in url]
        results['modes'][name] = {'stats': stats, 'rendererChunks': renderer_chunks}
        if renderer_chunks:
            raise AssertionError(f'{name}: downloaded WebGL renderer chunk {renderer_chunks}')
        if name == 'list' and (stats['mode'] != 'pending' or page.locator('#dial canvas').count()):
            raise AssertionError(f'list: renderer initialized: {stats}')
        if name == 'mobile' and (stats['mode'] != 'flat' or stats['tier'] != 'flat'):
            raise AssertionError(f'mobile: expected canvas fallback: {stats}')
        context.close()
    browser.close()

    mobile_samples = []
    mobile = p.chromium.launch(headless=True, args=['--enable-unsafe-swiftshader'])
    for _ in range(3):
        context = mobile.new_context(viewport={'width': 390, 'height': 844})
        page = context.new_page()
        page.add_init_script(INSTRUMENT)
        started = perf_counter()
        page.goto(base + '/journal/', wait_until='domcontentloaded')
        page.wait_for_function("window.__journalTimelineStats?.mode === 'flat' && window.__journalTimelineStats.renderCount > 0")
        values = page.evaluate("""() => {
          const nav = performance.getEntriesByType('navigation')[0];
          return {transferredBytes: performance.getEntriesByType('resource').reduce((n, e) => n + e.transferSize, 0),
            dclMs: Math.round(nav.domContentLoadedEventEnd), loadMs: Math.round(nav.loadEventEnd),
            longTasksMs: window.__phase52LongTasks, stages: window.__phase52Stages,
            stats: window.__journalTimelineStats};
        }""")
        values['wallToFirstFrameMs'] = round((perf_counter() - started) * 1000)
        latencies = []
        for selector in ['#prev', '#next']:
            t0 = perf_counter()
            page.locator(selector).click()
            latencies.append(round((perf_counter() - t0) * 1000, 1))
        values['interactionsMs'] = latencies
        mobile_samples.append(values)
        context.close()
    mobile.close()
    results['mobileSamples'] = mobile_samples

    no_webgl = p.chromium.launch(headless=True, args=['--disable-webgl'])
    fallback_samples = []
    for _ in range(3):
        context = no_webgl.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()
        page.add_init_script(INSTRUMENT)
        requests = []
        page.on('request', lambda request: requests.append(request.url))
        started = perf_counter()
        page.goto(base + '/journal/', wait_until='domcontentloaded')
        page.wait_for_function("window.__journalTimelineStats?.mode === 'flat' && window.__journalTimelineStats.renderCount > 0")
        values = page.evaluate("""() => {
          const nav = performance.getEntriesByType('navigation')[0];
          return {transferredBytes: performance.getEntriesByType('resource').reduce((n, e) => n + e.transferSize, 0),
            dclMs: Math.round(nav.domContentLoadedEventEnd), loadMs: Math.round(nav.loadEventEnd),
            longTasksMs: window.__phase52LongTasks, stages: window.__phase52Stages,
            stats: window.__journalTimelineStats};
        }""")
        values['wallToFirstFrameMs'] = round((perf_counter() - started) * 1000)
        values['rendererChunks'] = [url for url in requests if 'journal-three-' in url]
        latencies = []
        for selector in ['#prev', '#next']:
            t0 = perf_counter()
            page.locator(selector).click()
            latencies.append(round((perf_counter() - t0) * 1000, 1))
        values['interactionsMs'] = latencies
        if values['rendererChunks'] or values['stats']['mode'] != 'flat':
            raise AssertionError(f"forced no-WebGL unexpected renderer behavior: {values}")
        fallback_samples.append(values)
        context.close()
    no_webgl.close()
    results['fallbackSamples'] = fallback_samples
    results['modes']['forcedNoWebGL'] = fallback_samples[0]['stats']
    print('PASS repeated forced no-WebGL fallback samples', flush=True)
    no_webgl.close()

    try:
        accelerated = p.chromium.launch(headless=False)
        hardware_samples = []
        for _ in range(5):
            context = accelerated.new_context(viewport={'width': 1440, 'height': 900})
            page = context.new_page()
            page.add_init_script(INSTRUMENT)
            started = perf_counter()
            page.goto(base + '/journal/', wait_until='domcontentloaded', timeout=30000)
            page.wait_for_function("window.__journalTimelineStats?.mode === 'three' && window.__journalTimelineStats.renderCount > 0", timeout=30000)
            values = page.evaluate("""() => {
              const nav = performance.getEntriesByType('navigation')[0];
              const gl = document.querySelector('#dial canvas')?.getContext('webgl2');
              const ext = gl?.getExtension('WEBGL_debug_renderer_info');
              return {transferredBytes: performance.getEntriesByType('resource').reduce((n, e) => n + e.transferSize, 0),
                dclMs: Math.round(nav.domContentLoadedEventEnd), loadMs: Math.round(nav.loadEventEnd),
                longTasksMs: window.__phase52LongTasks, stages: window.__phase52Stages,
                renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'debug renderer unavailable',
                stats: window.__journalTimelineStats};
            }""")
            values['wallToFirstFrameMs'] = round((perf_counter() - started) * 1000)
            latencies = []
            for selector in ['#prev', '#next']:
                t0 = perf_counter()
                page.locator(selector).click()
                latencies.append(round((perf_counter() - t0) * 1000, 1))
            values['interactionsMs'] = latencies
            hardware_samples.append(values)
            context.close()
        results['hardwareAttempt'] = {'available': True, 'samples': hardware_samples}
        accelerated.close()
        print('PASS repeated accelerated Chromium samples', flush=True)
        accelerated.close()
    except Exception as error:
        results['hardwareAttempt'] = {'available': False, 'reason': str(error).splitlines()[0]}

server.shutdown()
server.server_close()
(OUT / 'chromium-trace.json').write_text(json.dumps({'traceEvents': trace_events}), encoding='utf-8')
run_tasks = [event for event in trace_events if event.get('name') == 'RunTask' and event.get('ph') == 'X']
long_run_tasks = sorted((event for event in run_tasks if event.get('dur', 0) >= 50000),
                        key=lambda event: event.get('dur', 0), reverse=True)
results['trace'] = {
    'eventCount': len(trace_events),
    'runTaskCount': len(run_tasks),
    'longRunTasksMs': [round(event['dur'] / 1000, 1) for event in long_run_tasks[:12]],
    'longRunTaskDetails': [
        {'durationMs': round(event['dur'] / 1000, 1), 'thread': event.get('tid'),
         'category': event.get('cat'), 'name': event.get('name')}
        for event in long_run_tasks[:12]
    ]
}
peaks = [max(sample['longTasksMs'], default=0) for sample in results['samples']]
latencies = [latency for sample in results['samples'] for latency in sample['interactionsMs']]
results['summary'] = {
    'transferBytes': [sample['transferredBytes'] for sample in results['samples']],
    'longTaskPeaksMs': peaks,
    'interactionMs': {'min': min(latencies), 'median': sorted(latencies)[len(latencies) // 2], 'max': max(latencies)},
    'headlessRenderer': results['samples'][0]['renderer'],
    'hardwareRenderer': results['hardwareAttempt'].get('samples', [{}])[0].get('renderer'),
    'fallbackTransferBytes': [sample['transferredBytes'] for sample in fallback_samples],
    'mobileTransferBytes': [sample['transferredBytes'] for sample in mobile_samples],
}
(OUT / 'performance-summary.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
print('PASS Phase 5.2 performance and renderer-path checks')
print(json.dumps(results['summary'], indent=2))
print(f"Trace: {OUT / 'chromium-trace.json'}")
