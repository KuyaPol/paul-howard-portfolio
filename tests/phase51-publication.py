"""Phase 5.1 documentary asset allowlist and direct-URL privacy checks."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
MARKDOWN_ALLOWLIST = {
    'ASSET_LICENSE_REGISTER.md',
    'browser-tracker.md',
    'generative-studies.md',
    'interaction-sketches.md',
    'interactive-experiments.md',
    'live-voice-to-text.md',
    'local-tools-notes.md',
    'serein.md',
}
DOCUMENT_ASSET_ALLOWLIST = {'SEREIN_Project_Case_Study.pdf'}
checks = 0


def check(value, label):
    global checks
    checks += 1
    if not value:
        raise AssertionError(label)


markdown = {p.name for p in (PUBLIC / 'docs').iterdir() if p.is_file()}
docs = {p.name for p in (PUBLIC / 'assets' / 'docs').iterdir() if p.is_file()}
check(markdown == MARKDOWN_ALLOWLIST, 'exact eight-document Markdown allowlist')
check(docs == DOCUMENT_ASSET_ALLOWLIST, 'exact documentary asset allowlist')
check((ROOT / 'assets/docs/Paul-Howard-Chavez.pdf').is_file(), 'original résumé retained locally')
check((ROOT / 'assets/docs/SEREIN_Full_Project_Proposal_Paul_Howard_Chavez.pdf').is_file(),
      'original full proposal retained locally')
check((ROOT / 'assets/docs/serein-results.txt').is_file(), 'original results file retained locally')

public_paths = [p.relative_to(PUBLIC).as_posix().lower() for p in PUBLIC.rglob('*')]
check(not any('screenshot' in p or '__pycache__' in p or p.endswith('.pyc') for p in public_paths),
      'screenshots and cache files excluded')
check(not any(p.endswith('.log') or p == 'debug.log' for p in public_paths),
      'debug logs excluded')
check(not (PUBLIC / 'docs' / 'phase5-release-verification.md').exists(),
      'internal Phase 5 review report excluded')
public_text = '\n'.join(
    p.read_text(encoding='utf-8', errors='ignore')
    for p in PUBLIC.rglob('*')
    if p.is_file() and p.suffix.lower() in {'.html', '.js', '.css', '.json', '.md', '.txt'}
)
check('Paul-Howard-Chavez.pdf' not in public_text
      and 'SEREIN_Full_Project_Proposal_Paul_Howard_Chavez.pdf' not in public_text
      and 'serein-results.txt' not in public_text,
      'withheld documents have no public text references')


class Quiet(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}'


def status(path):
    try:
        with urlopen(base + path, timeout=5) as response:
            return response.status
    except HTTPError as error:
        return error.code


check(status('/assets/docs/SEREIN_Project_Case_Study.pdf') == 200,
      'approved public case study remains retrievable')
for path in [
    '/assets/docs/Paul-Howard-Chavez.pdf',
    '/assets/docs/SEREIN_Full_Project_Proposal_Paul_Howard_Chavez.pdf',
    '/assets/docs/serein-results.txt',
    '/docs/phase45-owner-review.md',
    '/docs/phase5-release-verification.md',
    '/docs/phase51-release-verification.md',
    '/docs/phase51-evidence-reconciliation.md',
    '/docs/phase52-release-review.md',
    '/docs/phase60-final-preflight.md',
    '/docs/phase60-release-file-inventory.txt',
    '/screenshots/phase51/after/journal-1024x768-direct.png',
    '/screenshots/phase51/after/journal-1440x900-direct.png',
    '/screenshots/phase52/performance-summary.json',
    '/screenshots/phase52/chromium-trace.json',
    '/screenshots/phase52/no-webgl-trace.json',
    '/screenshots/phase52/no-webgl-1440-before.png',
    '/screenshots/phase52/no-webgl-1440-after.png',
    '/screenshots/phase52/performance-after.json',
    '/screenshots/phase60/interaction-after.json',
    '/debug.log',
]:
    check(status(path) == 404, f'direct URL withheld with 404: {path}')

server.shutdown()
server.server_close()
print(f'PASS {checks} Phase 5.1 publication checks')
