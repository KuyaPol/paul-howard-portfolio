"""Phase 4.4.1 journal acceptance and browser regression checks."""
from copy import deepcopy
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import json
import os
import re
import runpy

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots" / "phase44.1"
SHOTS.mkdir(parents=True, exist_ok=True)
os.chdir(ROOT)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
data = json.loads((ROOT / "data/journal-records.json").read_text(encoding="utf-8"))
records = data["records"]
assert len(records) == 23
assert len({row["id"] for row in records}) == 23
assert [row["date"] for row in records] == sorted(row["date"] for row in records)
refs = [source for row in records for source in row["source"] if source.startswith("https://github.com/")]
assert len(refs) == 20
week_counts = {}
for row in records:
    day = date.fromisoformat(row["date"])
    week = (day - timedelta(days=day.weekday())).isoformat()
    week_counts[week] = week_counts.get(week, 0) + 1
grade12 = next(row for row in records if row["id"] == "evt-f1a221eb05271c")
assert grade12["role"] == "Lead Developer" and grade12["roleEvidence"] == "Owner-reported"
sanitize = runpy.run_path(str(ROOT / "scripts/generate-journal.py"))["sanitize"]
round_trip = sanitize({"records": [grade12]})["records"][0]
assert round_trip["role"] == grade12["role"] and round_trip["roleEvidence"] == grade12["roleEvidence"]
build_source = (ROOT / "build.mjs").read_text(encoding="utf-8")
allowlist = re.search(r"const APPROVED_PUBLIC_DOCS = \[(.*?)\];", build_source, re.S).group(1)
assert re.findall(r"'([^']+)'", allowlist) == [
    "ASSET_LICENSE_REGISTER.md", "browser-tracker.md", "generative-studies.md",
    "interaction-sketches.md", "interactive-experiments.md", "live-voice-to-text.md",
    "local-tools-notes.md", "serein.md",
]
page_source = (ROOT / "journal/index.html").read_text(encoding="utf-8")
assert page_source.count('class="journal-source-link"') == 20
assert 'class="journal-role"' in page_source and "Owner-reported" in page_source
source_hrefs = re.findall(r'class="journal-source-link" href="([^"]+)"', page_source)
assert set(source_hrefs) == set(refs)

errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"])
    for width, height in [(1440, 900), (390, 844)]:
        context = browser.new_context(viewport={"width": width, "height": height},
                                      is_mobile=width <= 760, has_touch=width <= 760)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{base}/journal/", wait_until="networkidle")
        page.wait_for_function("() => document.querySelector('#jt-count')?.textContent.includes('23 of 23')")
        page.wait_for_function("() => document.querySelector('#dial')?.dataset.mode !== undefined")
        assert page.locator(".journal-entry").count() == 23
        assert not page.locator("#timeline-view").evaluate("e => e.hidden")
        assert page.get_by_role("navigation", name="Breadcrumb").is_visible()
        assert page.locator("#chart").get_attribute("role") == "group"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width > 760:
            rect = page.locator("#timeline-view").bounding_box()
            assert rect["y"] + rect["height"] <= height + 2, rect
            page.screenshot(path=str(SHOTS / "desktop-1440x900.png"))
        else:
            page.screenshot(path=str(SHOTS / "mobile-390x844.png"), full_page=True)

        weeks = page.locator("#chart .week")
        assert weeks.count() > 10
        for i in range(weeks.count()):
            week = weeks.nth(i)
            expected = int(re.search(r"(\d+) recorded milestone", week.get_attribute("aria-label")).group(1))
            assert expected == week_counts[week.get_attribute("data-week")]
            squares = week.locator(".block")
            assert squares.count() == expected
            assert all(
                squares.nth(j).bounding_box()["height"] >= 5
                and squares.nth(j).bounding_box()["width"] >= 5
                for j in range(squares.count())
            )
        assert page.locator("#chart .week[aria-pressed='true']").count() == 1

        # Combined filters with no records preserve the chosen values and expose reset.
        page.locator("#jt-year").select_option("2021")
        page.locator("#jt-project").select_option(label="SEREIN")
        assert not page.locator("#journal-empty").evaluate("e => e.hidden")
        assert page.locator("#jt-year").input_value() == "2021"
        assert page.locator("#jt-project").input_value() == "SEREIN"
        assert page.locator("#jt-count").inner_text() == "0 of 23 dated records"
        page.locator("#jt-empty-reset").click()
        assert page.locator("#jt-count").inner_text() == "23 of 23 dated records"

        if width > 760:
            # Drag across weekly squares and the dial; each gesture selects a different record.
            chart = page.locator("#chart")
            week_boxes = [chart.locator(".week").nth(i).bounding_box() for i in range(weeks.count())]
            start_x = week_boxes[0]["x"] + week_boxes[0]["width"] / 2
            end_x = week_boxes[-1]["x"] + week_boxes[-1]["width"] / 2
            before_chart = page.locator("#record-title").inner_text()
            page.mouse.move(start_x, week_boxes[0]["y"] + 8)
            page.mouse.down()
            page.mouse.move(end_x, week_boxes[-1]["y"] + 8, steps=8)
            page.mouse.up()
            assert page.locator("#record-title").inner_text() != before_chart
            before_dial = page.locator("#record-title").inner_text()
            dial = page.locator("#dial").bounding_box()
            page.mouse.move(dial["x"] + 800, dial["y"] + 150)
            page.mouse.down()
            page.mouse.move(dial["x"] + 900, dial["y"] + 150, steps=8)
            page.mouse.up()
            assert page.locator("#record-title").inner_text() != before_dial

            # Pause freezes the selected record; resume advances again.
            page.locator("#dial").focus()
            page.keyboard.press("Home")
            play = page.locator("#pause")
            play.click()
            assert play.get_attribute("aria-label") == "Pause timeline"
            page.wait_for_timeout(850)
            play.click()
            assert play.get_attribute("aria-label") == "Play timeline"
            paused_title = page.locator("#record-title").inner_text()
            page.wait_for_timeout(1900)
            assert page.locator("#record-title").inner_text() == paused_title
            play.click()
            page.wait_for_function(
                "title => document.querySelector('#record-title').textContent !== title",
                arg=paused_title, timeout=3000
            )
            play.click()
        context.close()

    # Static, no-JavaScript list retains every public GitHub link and role evidence.
    no_js = browser.new_context(java_script_enabled=False)
    page = no_js.new_page()
    page.goto(f"{base}/journal/", wait_until="load")
    assert page.locator("#list-view").is_visible()
    assert page.locator(".journal-source-link").count() == 20
    assert page.locator(".journal-source-link[target='_blank'][rel='noopener noreferrer']").count() == 20
    assert all(f'id="{row["id"]}"' in page_source for row in records)
    assert page.locator("#evt-f1a221eb05271c .journal-role").inner_text().find("Owner-reported") >= 0
    no_js.close()

    # Direct event URL selects the stable record and displays its owner-reported role.
    direct = browser.new_page()
    direct.on("pageerror", lambda error: errors.append(str(error)))
    direct.goto(f"{base}/journal/#evt-f1a221eb05271c", wait_until="networkidle")
    direct.wait_for_function("() => document.querySelector('#record-title')?.textContent.includes('School project archive')")
    assert direct.locator("#record-role").inner_text() == "Role: Lead Developer · Role evidence: Owner-reported"
    direct.close()

    # Reduced motion disables playback and uses immediate selection.
    reduced = browser.new_context(reduced_motion="reduce", viewport={"width": 1440, "height": 900})
    page = reduced.new_page()
    page.goto(f"{base}/journal/", wait_until="networkidle")
    page.wait_for_function("() => document.querySelector('#dial')?.dataset.mode !== undefined")
    assert page.locator("#pause").is_disabled()
    assert page.locator("#dial").get_attribute("data-mode") in {"three", "flat"}
    before = page.locator("#record-title").inner_text()
    page.locator("#dial").focus()
    page.keyboard.press("ArrowRight")
    assert page.locator("#record-title").inner_text() != before
    reduced.close()

    # A forced WebGL-unavailable browser retains the 2D perspective renderer.
    fallback = browser.new_context(viewport={"width": 1440, "height": 900})
    fallback.add_init_script("Object.defineProperty(window, 'WebGLRenderingContext', { configurable: true, value: undefined })")
    page = fallback.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{base}/journal/", wait_until="networkidle")
    page.wait_for_function("() => document.querySelector('#dial')?.dataset.mode === 'flat'")
    assert page.locator("#dial canvas").count() == 1
    fallback.close()

    # Long details stay readable in a bounded, scrollable card with controls visible.
    long_data = deepcopy(data)
    long_record = next(row for row in long_data["records"] if row["id"] == "evt-f1a221eb05271c")
    long_record["outcome"] = "Long evidence detail. " * 700
    long_context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = long_context.new_page()
    page.route("**/data/journal-records.json", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(long_data)
    ))
    page.goto(f"{base}/journal/#evt-f1a221eb05271c", wait_until="networkidle")
    page.wait_for_function("() => document.querySelector('#record-role')?.textContent.includes('Lead Developer')")
    assert page.locator("#record-content").evaluate("e => e.scrollHeight > e.clientHeight")
    assert page.locator("#chart").is_visible() and page.locator("#pause").is_visible()
    long_context.close()
    browser.close()
server.shutdown()
assert not errors, errors
print("PASS Phase 4.4.1 journal suite; screenshots saved in screenshots/phase44.1; no browser exceptions")
