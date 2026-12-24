"""Phase 4.6 adaptive graphics, journal, accessibility, and performance checks.
Run `python tests/phase46-regression.py --baseline` before implementation capture,
then `python tests/phase46-regression.py` for final checks and measurements.
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from urllib.parse import urlsplit
import json, os, re, sys, time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SERVE_ROOT = Path(os.environ.get("SITE_ROOT", ROOT)).resolve()
os.chdir(SERVE_ROOT)
OUT = ROOT / "screenshots" / "phase46"
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_): pass
server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
errors, checks = [], 0
def check(value, label):
    global checks
    checks += 1
    if not value: raise AssertionError(label)
def setup_page(browser, width, height, *, mobile=False, reduced=False, low=False):
    context = browser.new_context(viewport={"width": width, "height": height},
        device_scale_factor=3 if mobile else 1, is_mobile=mobile, has_touch=mobile,
        reduced_motion="reduce" if reduced else "no-preference")
    context.add_init_script("localStorage.setItem('ph:visitor-tour:v1', JSON.stringify({version:1,status:'skipped',step:0})); window.__phase46Tasks=[]; if(window.PerformanceObserver){try{new PerformanceObserver(l=>window.__phase46Tasks.push(...l.getEntries().map(e=>e.duration))).observe({type:'longtask',buffered:true})}catch(e){}}" + (
        "Object.defineProperty(navigator,'hardwareConcurrency',{configurable:true,value:2}); Object.defineProperty(navigator,'deviceMemory',{configurable:true,value:2});" if low else ""))
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    return context, page

if "--baseline" in sys.argv:
    target = OUT / "before"
    target.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
        for width, height, mobile, label in [(1440, 900, False, "desktop-1440x900"), (414, 736, True, "mobile-414x736")]:
            context, page = setup_page(browser, width, height, mobile=mobile)
            page.goto(f"{base}/", wait_until="networkidle")
            page.wait_for_timeout(500)
            page.screenshot(path=str(target / f"home-{label}.png"))
            page.goto(f"{base}/journal/", wait_until="networkidle")
            page.wait_for_function("() => document.querySelector('#dial')?.dataset.mode")
            page.screenshot(path=str(target / f"journal-{label}.png"))
            context.close()
        browser.close()
    server.shutdown()
    print(f"Captured Phase 4.6 before screenshots in {target}")
    raise SystemExit(0)

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "after").mkdir(parents=True, exist_ok=True)
metrics = {"browser": "Chromium (Playwright)", "webkit": "not installed; no Safari/WebKit claim", "viewports": [320, 375, 390, 414, 768, 1024, 1440], "measurements": {}}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])

    # Responsive routes, overflow, navigation, focus, touch controls, and core contrast.
    routes = ["/", "/about/", "/work/", "/journal/", "/beyond-the-portfolio/",
              "/projects/cafe.html", "/projects/serein.html", "/projects/live-voice-to-text.html",
              "/privacy/", "/terms/"]
    for width, height in [(320,568),(375,667),(390,844),(414,736),(768,1024),(1024,768),(1440,900)]:
        mobile = width <= 414
        context, page = setup_page(browser, width, height, mobile=mobile)
        for route in routes:
            response = page.goto(base + route, wait_until="domcontentloaded")
            check(response is not None and response.status == 200, f"{width}px {route} loads")
            check(page.locator("h1").count() >= 1, f"{width}px {route} has a main heading")
            check(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), f"{width}px {route} has no horizontal overflow")
        if mobile:
            page.goto(base + "/", wait_until="domcontentloaded")
            toggle = page.locator(".menu-toggle")
            target_box = toggle.bounding_box()
            check(toggle.is_visible() and target_box["height"] >= 44, f"{width}px mobile menu target >=44px (measured {target_box['height']:.1f}px)")
            toggle.click()
            check(toggle.get_attribute("aria-expanded") == "true", f"{width}px mobile navigation opens")
            check(page.locator(".compact-links a").first.is_visible(), f"{width}px mobile navigation links visible")
        if width == 1440:
            page.goto(base + "/", wait_until="domcontentloaded")
            type_sizes = page.evaluate("""() => ({
              h2: parseFloat(getComputedStyle(document.querySelector('#capabilities-title')).fontSize),
              h3: parseFloat(getComputedStyle(document.querySelector('#scene-capabilities h3')).fontSize),
              body: parseFloat(getComputedStyle(document.body).fontSize)
            })""")
            check(type_sizes["h2"] >= type_sizes["h3"] * 1.25 and type_sizes["h3"] > type_sizes["body"],
                  f"rendered heading hierarchy h2/h3/body={type_sizes}")
            metrics["measurements"]["home-typography"] = type_sizes
            page.goto(base + "/about/", wait_until="domcontentloaded")
            page.keyboard.press("Tab")
            check(page.locator(":focus").evaluate("e => e.classList.contains('skip-link')"), "skip link is first keyboard target")
            outline = page.locator(":focus").evaluate("e => getComputedStyle(e).outlineStyle")
            check(outline not in ("none", "hidden"), "keyboard focus indicator is visible")
            ratios = page.evaluate("""() => { const rgb=s=>s.match(/[\\d.]+/g).slice(0,3).map(Number); const lin=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}; const lum=c=>{let [r,g,b]=rgb(c).map(lin);return .2126*r+.7152*g+.0722*b}; const bg=getComputedStyle(document.body).backgroundColor, fg=getComputedStyle(document.body).color; const L1=lum(bg),L2=lum(fg); return (Math.max(L1,L2)+.05)/(Math.min(L1,L2)+.05)}""")
            check(ratios >= 4.5, f"body text contrast >=4.5:1 ({ratios:.2f})")
        context.close()

    # Main Signal Sphere: actual desktop tier, constrained tier, mobile baseline, off-screen suspension.
    for width, height, mobile, low, label in [(1440,900,False,False,"desktop"),(1440,900,False,True,"low-tier"),(414,736,True,True,"iphone-class-emulation")]:
        context, page = setup_page(browser, width, height, mobile=mobile, low=low)
        started = time.perf_counter()
        page.goto(base + "/", wait_until="load")
        page.wait_for_timeout(1800)
        nav = page.evaluate("() => {const n=performance.getEntriesByType('navigation')[0]; return {domContentLoadedMs:Math.round(n.domContentLoadedEventEnd), loadMs:Math.round(n.loadEventEnd), transferBytes:n.transferSize||0, heapBytes:performance.memory?.usedJSHeapSize||null, tasks:window.__phase46Tasks||[]}}")
        if mobile:
            check(page.locator("html").evaluate("e=>e.classList.contains('no-webgl')") or page.locator(".scene-fallback").is_visible(), "iPhone-class emulation uses no-WebGL baseline")
            tier = "mobile-fallback"
            frames = 0
        else:
            check(page.evaluate("!!window.__prototypeSceneStats"), f"{label} scene stats available")
            tier = page.evaluate("window.__prototypeSceneStats.tier")
            check((tier == "low" if low else tier in {"high", "balanced"}), f"{label} selected tier {tier}")
            frames = page.evaluate("window.__prototypeSceneStats.frames")
            page.mouse.move(width * .45, height * .45)
            page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true}); document.dispatchEvent(new Event('visibilitychange'))")
            page.wait_for_function("() => window.__prototypeSceneStats && !window.__prototypeSceneStats.running")
            stopped = page.evaluate("window.__prototypeSceneStats.frames")
            page.wait_for_timeout(450)
            check(page.evaluate("window.__prototypeSceneStats.frames") == stopped, "hidden-page sphere stops rendering")
            page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false}); document.dispatchEvent(new Event('visibilitychange'))")
            page.mouse.move(width * .45, height * .45)
            check(page.evaluate("window.__prototypeSceneStats.visualInViewport"), "sphere resumes when page becomes visible")
        elapsed = round(time.perf_counter() - started, 3)
        metrics["measurements"][label] = {**nav, "tier": tier, "framesAfterLoadWindow": frames, "elapsedSeconds": elapsed}
        if label in ("desktop", "iphone-class-emulation"):
            page.screenshot(path=str(OUT / "after" / f"home-{('desktop-1440x900' if not mobile else 'mobile-414x736')}.png"))
        context.close()

    # Journal desktop and mobile: canvas cap, active-record visibility, touch, playback, off-screen suspension.
    for width, height, mobile, label in [(1440,900,False,"desktop"),(390,844,True,"mobile")]:
        context, page = setup_page(browser, width, height, mobile=mobile)
        page.goto(base + "/journal/", wait_until="networkidle")
        page.wait_for_function("() => document.querySelector('#dial')?.dataset.mode && window.__journalTimelineStats?.renderCount > 0")
        check(page.locator(".journal-entry").count() == 23, f"{label} journal has all 23 records")
        card = page.locator("#activity").bounding_box()
        check(card["x"] + card["width"] <= width + 1, f"{label} journal card fits viewport")
        check(page.locator("#record-title").is_visible(), f"{label} selected timeline entry remains visible in its record card")
        canvas_width = page.evaluate("window.__journalTimelineStats.renderWidth")
        check(canvas_width <= 2250, f"{label} journal render width <=2250 ({canvas_width})")
        page.screenshot(path=str(OUT / "after" / f"journal-{('desktop-1440x900' if not mobile else 'mobile-414x736')}.png"))
        if not mobile:
            before = page.locator("#record-title").inner_text()
            chart = page.locator("#chart"); box0=chart.locator(".week").first.bounding_box(); box1=chart.locator(".week").last.bounding_box()
            page.mouse.move(box0["x"]+3,box0["y"]+box0["height"]/2); page.mouse.down(); page.mouse.move(box1["x"]+box1["width"]-3,box1["y"]+box1["height"]/2,steps=8); page.mouse.up()
            check(page.locator("#record-title").inner_text()!=before, "chart dragging changes selected entry")
            before=page.locator("#record-title").inner_text(); db=page.locator("#dial").bounding_box()
            page.mouse.move(db["x"]+db["width"]*.20,db["y"]+db["height"]*.18); page.mouse.down(); page.mouse.move(db["x"]+db["width"]*.40,db["y"]+db["height"]*.18,steps=8); page.mouse.up()
            check(page.locator("#record-title").inner_text()!=before, "dial dragging changes selected entry")
            play=page.locator("#pause"); play.click(); check(play.get_attribute("aria-label")=="Pause timeline", "playback starts")
            page.wait_for_timeout(1900); play.click(); check(play.get_attribute("aria-label")=="Play timeline", "pause stops playback")
            paused=page.locator("#record-title").inner_text(); page.wait_for_timeout(1900); check(page.locator("#record-title").inner_text()==paused, "paused entry remains stable")
            play.click(); check(play.get_attribute("aria-label")=="Pause timeline", "resume continues playback"); play.click()
            page.locator('.jt-view[data-view="list"]').click()
            check(page.evaluate("window.__journalTimelineStats.inViewport === false && !window.__journalTimelineStats.playing"), "timeline rendering and playback stop when interactive view is hidden")
            long_context, long_page = setup_page(browser,1440,900)
            data=json.loads((ROOT/"data/journal-records.json").read_text(encoding="utf-8"))
            item=next(row for row in data["records"] if row["id"]=="evt-f1a221eb05271c"); item["outcome"]="Long evidence detail. "*700
            long_page.route("**/data/journal-records.json",lambda route: route.fulfill(status=200,content_type="application/json",body=json.dumps(data)))
            long_page.goto(base+"/journal/#evt-f1a221eb05271c",wait_until="networkidle")
            long_page.wait_for_function("() => document.querySelector('#record-content')?.scrollHeight > document.querySelector('#record-content')?.clientHeight")
            check(long_page.locator("#pause").is_visible() and long_page.locator("#chart").is_visible(), "long details scroll without hiding chart and playback controls")
            long_context.close()
        else:
            # Real touch input via Chromium DevTools, not a synthetic mouse gesture.
            before=page.locator("#record-title").inner_text(); db=page.locator("#dial").bounding_box(); cdp=context.new_cdp_session(page)
            cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":db["x"]+db["width"]*.75,"y":db["y"]+db["height"]*.55,"id":1}]})
            cdp.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":db["x"]+db["width"]*.42,"y":db["y"]+db["height"]*.55,"id":1}]})
            cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
            check(page.locator("#record-title").inner_text()!=before,"touch drag changes selected journal entry")
        metrics["measurements"][f"journal-{label}"]={"mode":page.evaluate("window.__journalTimelineStats.mode"),"tier":page.evaluate("window.__journalTimelineStats.tier"),"renderWidth":canvas_width,"renderCount":page.evaluate("window.__journalTimelineStats.renderCount")}
        context.close()

    # Test the absolute 2250px render-width ceiling at a wide DPR 2 viewport.
    wide, page = setup_page(browser, 2560, 1440, mobile=False)
    wide.add_init_script("Object.defineProperty(window,'devicePixelRatio',{configurable:true,value:2})")
    page.goto(base+"/journal/",wait_until="networkidle")
    page.wait_for_function("() => window.__journalTimelineStats?.renderWidth > 0")
    wide_width=page.evaluate("window.__journalTimelineStats.renderWidth")
    check(wide_width<=2250,f"wide DPR2 journal buffer capped at 2250 ({wide_width})")
    metrics["measurements"]["journal-wide-dpr2"]={"viewportWidth":2560,"devicePixelRatio":2,"renderWidth":wide_width}
    wide.close()

    # No-JavaScript list, source links, stable IDs, approved docs only, and private note exclusion.
    nojs=browser.new_context(java_script_enabled=False); page=nojs.new_page(); page.goto(base+"/journal/",wait_until="load")
    check(page.locator(".journal-entry").count()==23,"no-JS chronological list preserves 23 entries")
    check(page.locator(".journal-source-link").count()==20,"no-JS list preserves 20 source references")
    check(page.locator(".journal-source-link[target='_blank'][rel='noopener noreferrer']").count()==20,"all source links safely open new tabs")
    nojs.close()
    allowed={"ASSET_LICENSE_REGISTER.md","browser-tracker.md","generative-studies.md","interaction-sketches.md","interactive-experiments.md","live-voice-to-text.md","local-tools-notes.md","serein.md"}
    published={p.name for p in (ROOT/"public/docs").glob("*.md")}
    check(published==allowed,"public docs match the eight-file allowlist")
    check(not (ROOT/"public/docs/phase45-owner-review.md").exists(),"internal owner-review note is excluded")
    note=(ROOT/"docs/phase45-owner-review.md").read_text(encoding="utf-8")
    check("Owner has confirmed the existing email address" in note and "LinkedIn profile" in note,"internal note reflects Owner-confirmed email and LinkedIn")
    check((ROOT/"assets/docs/Paul-Howard-Chavez.pdf").is_file(),"existing resume asset remains present")
    browser.close()

server.shutdown()
check(not errors, "no browser exceptions: " + "; ".join(errors[:3]))
(OUT/"performance.json").write_text(json.dumps(metrics,indent=2)+"\n",encoding="utf-8")
print(f"PASS: {checks} Phase 4.6 regression assertions; performance data: {OUT/'performance.json'}; screenshots: {OUT/'after'}")
