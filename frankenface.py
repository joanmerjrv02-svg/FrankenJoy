"""
FrankenFace v0.1 - Local HTTP bridge for the FrankenJoy arcade (hackathon build).

Existing reasoning workflow (FrankenLoop): POST /api/evaluate, /api/verify, /api/outcome, GET /api/report.
Stations (thin adapters over the real modules; every result comes from executing them):
  ROOTS             POST /api/roots/{radish|ginger|mandrake}   offline synthetic transport, or live (opt-in flag)
  ANALYTICS LAB     POST /api/sight/analyze, /api/sight/hybrid, /api/temporal/compare
  INDEX LAB         POST /api/index/diagnose
  OPERATING ROOM    POST /api/fix/workspace, /api/fix/audit, /api/fix/apply, /api/fix/rollback, /api/fix/file
  PRIVACY VAULT     POST /api/shield/export
  PUBLISHING STUDIO POST /api/axe/image, /api/axe/meta, /api/axe/tldr; GET /api/artifact/<id>
  GET /api/examples  clearly labelled SYNTHETIC inputs (no findings are hardcoded)

Security: loopback bind only; Host and Origin validated (no CORS); JSON content type and bounded bodies;
strict request schemas; fixed error categories (no exception text); no browser-supplied filesystem paths;
uploads and generated files live in a bounded temporary sandbox; downloads only for files the server created.
Repairs only in synthetic workspaces created by this server, through FrankenFix's own HMAC authorization.
Live acquisition is disabled unless the server is started with --allow-live (credentials from env only).

Usage:
  python frankenface.py            -> integration smoke test (real HTTP on 127.0.0.1, synthetic data, no live APIs)
  python frankenface.py --server [--port 8080] [--allow-live]
"""

import json
import os
import re
import secrets
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, Optional
from urllib.parse import urlparse, parse_qs

from frankenloop import FrankenLoop

ALLOWED_STATIC_FILES = {'/': 'index.html', '/style.css': 'style.css', '/app.js': 'app.js'}
MIME_TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
              '.js': 'application/javascript; charset=utf-8'}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 3_000_000
MAX_CSV = 1_000_000
SANDBOX_MAX_BYTES = 100_000_000
SANDBOX_MAX_ITEMS = 100
SECURITY_HEADERS = {'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
                    'X-Frame-Options': 'DENY', 'Cross-Origin-Resource-Policy': 'same-origin',
                    'Content-Security-Policy': "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
                                               "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}
SYNTHETIC = 'SYNTHETIC_EXAMPLE_NOT_REAL_DATA'


class ApiError(Exception):
    """Fixed category and HTTP status only; never echoes input or exception text."""

    def __init__(self, status: int, category: str):
        super().__init__(category)
        self.status, self.category = status, category

class Sandbox:
    """Bounded temporary area owned by the server: uploads, synthetic workspaces, ledgers and artifacts."""

    def __init__(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix='frankenface-'))
        self.items = 0
        self.artifacts: Dict[str, Dict[str, str]] = {}

    def _budget(self) -> None:
        size = sum(os.path.getsize(os.path.join(b, f)) for b, _, fs in os.walk(self.root) for f in fs)
        if size > SANDBOX_MAX_BYTES or self.items >= SANDBOX_MAX_ITEMS:
            raise ApiError(507, 'SANDBOX_FULL')

    def new_dir(self, kind: str) -> str:
        self._budget()
        self.items += 1
        path = os.path.join(self.root, kind, secrets.token_hex(16))
        os.makedirs(path)
        return path

    def write_upload(self, text: str, suffix: str = '.csv') -> str:
        path = os.path.join(self.new_dir('uploads'), 'upload' + suffix)
        with open(path, 'x', encoding='utf-8', newline='') as handle:
            handle.write(text)
        return path

    def register_artifact(self, path: str, filename: str) -> str:
        token = secrets.token_hex(16)
        self.artifacts[token] = {'path': path, 'filename': filename}
        return token

    def artifact(self, token: str) -> Optional[Dict[str, str]]:
        return self.artifacts.get(token) if re.fullmatch(r'[0-9a-f]{32}', token or '') else None

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def _check(body, spec: Dict[str, tuple]) -> Dict[str, Any]:
    """Strict schema: spec maps key -> (type or tuple of types, required, max_len or None). Unknown keys rejected."""
    if not isinstance(body, dict):
        raise ApiError(400, 'JSON_OBJECT_REQUIRED')
    if set(body) - set(spec):
        raise ApiError(400, 'UNKNOWN_FIELD')
    out = {}
    for key, (kind, required, limit) in spec.items():
        if key not in body or body[key] is None:
            if required:
                raise ApiError(400, 'MISSING_FIELD_' + key.upper())
            continue
        value = body[key]
        if isinstance(value, bool) and kind is not bool and bool not in (kind if isinstance(kind, tuple) else (kind,)):
            raise ApiError(400, 'INVALID_FIELD_' + key.upper())
        if not isinstance(value, kind):
            raise ApiError(400, 'INVALID_FIELD_' + key.upper())
        if limit is not None and (len(value) if isinstance(value, (str, list)) else len(json.dumps(value))) > limit:
            raise ApiError(413, 'FIELD_TOO_LARGE_' + key.upper())
        out[key] = value
    return out


def _now() -> datetime:
    return datetime.now(timezone.utc)

# ------------------------------------------------------------------ synthetic inputs (inputs only, never results)
DEMO_SITE = 'https://www.rosas-joy-demo.co'
DEMO_PROPERTY = 'sc-domain:rosas-joy-demo.co'
GSC_HEADER = 'Query,Page,Clicks,Impressions,CTR,Position'
EXAMPLES = {
    'label': SYNTHETIC,
    'note': 'Fictional florist data for judges. Every finding shown in the UI is computed by the modules from these inputs.',
    'gsc_previous_csv': '\n'.join([GSC_HEADER, f'rosas rojas,{DEMO_SITE}/rosas,30,1500,2.00%,5.1',
                                   f'ramo de novia,{DEMO_SITE}/bodas,35,850,4.12%,3.4',
                                   f'flores a domicilio,{DEMO_SITE}/,90,2400,3.75%,4.9',
                                   f'girasoles,{DEMO_SITE}/girasoles,6,650,0.92%,11.2']) + '\n',
    'gsc_current_csv': '\n'.join([GSC_HEADER, f'rosas rojas,{DEMO_SITE}/rosas,12,1800,0.67%,7.2',
                                  f'ramo de novia,{DEMO_SITE}/bodas,40,900,4.44%,3.1',
                                  f'flores a domicilio,{DEMO_SITE}/,95,2600,3.65%,4.8',
                                  f'girasoles,{DEMO_SITE}/girasoles,2,700,0.29%,18.5']) + '\n',
    'ga4_csv': 'Landing page,Sessions,Engaged sessions,Engagement rate,Key events\n'
               '/rosas,520,110,21.15%,0\n/bodas,310,240,77.42%,18\n/,900,600,66.67%,25\n/girasoles,80,20,25.00%,0\n',
    'previous_period': {'start': '2025-01-01', 'end': '2025-01-28'},
    'current_period': {'start': '2025-01-29', 'end': '2025-02-25'},
    'fix_html': ('<!doctype html>\n<html lang="es">\n<head>\n<meta name="viewport" content="width=device-width">\n'
                 '<title>Rosas Joy</title>\n<title>Rosas Joy</title>\n<meta name="description" content="Rosas a domicilio">\n'
                 '</head>\n<body>\n<img src="img/rosa.png" alt="Ramo de rosas rojas">\n<img src="img/rosa.png">\n'
                 '</body>\n</html>\n'),
    'tldr': {'topic': 'Rosas Joy, February (synthetic)',
             'facts': [{'claim': 'Clicks for "rosas rojas" fell from 30 to 12 between the two synthetic periods',
                        'source': 'gsc-demo'},
                       {'claim': 'The /bodas landing page recorded 18 key events in the synthetic GA4 export',
                        'source': 'ga4-demo'},
                       {'claim': 'Rosas Joy is the best florist in town', 'source': 'no-reference'}],
             'references': {'gsc-demo': {'title': 'Synthetic GSC export (demo)', 'url': DEMO_SITE + '/demo/gsc'},
                            'ga4-demo': {'title': 'Synthetic GA4 export (demo)', 'url': DEMO_SITE + '/demo/ga4'}}},
    'protected_domains': ['rosas-joy-demo.co'], 'protected_terms': ['brand:Rosas Joy']}


def _png(w: int, h: int) -> bytes:
    import struct
    import zlib
    raw = b''.join(b'\x00' + b'\xc0\x30\x40' * w for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def _demo_mandrake() -> Dict[str, Any]:
    """Runs the real Mandrake engine against Mandrake's own synthetic network (no sockets, no DNS)."""
    from mandrake import Mandrake, FakeNet, FakeClock
    clock = FakeClock()
    net = FakeNet(clock)
    ip = '93.184.215.14'
    net.dns['www.rosas-joy-demo.co'] = [ip]
    net.route(ip, '/robots.txt', body='User-agent: *\nAllow: /\n', content_type='text/plain')
    net.route(ip, '/rosas', headers=[('X-Robots-Tag', 'noindex')],
              body='<html lang="es"><head><title>Rosas rojas</title><link rel="canonical" href="'
                   + DEMO_SITE + '/rosas"></head><body><h1>Rosas rojas</h1><img src="/r.jpg"></body></html>')
    net.route(ip, '/sitemap.xml', content_type='application/xml',
              body='<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                   f'<url><loc>{DEMO_SITE}/rosas</loc></url></urlset>')
    engine = Mandrake(resolver=net.resolver, connect=net.connect, tls_wrap=net.tls_wrap, clock=clock,
                      sleep=clock.sleep, min_interval=0.0)
    return engine.inspect(DEMO_SITE + '/rosas', sitemaps=True, sitemap_urls=[DEMO_SITE + '/sitemap.xml'])

def _demo_radish() -> Dict[str, Any]:
    """Real Radish code path with a scripted transport and a synthetic token (no network)."""
    import radish
    from datetime import date
    rows = [{'keys': [f'{DEMO_SITE}/rosas'], 'clicks': 12, 'impressions': 1800, 'ctr': 12 / 1800, 'position': 7.2},
            {'keys': [f'{DEMO_SITE}/bodas'], 'clicks': 40, 'impressions': 900, 'ctr': 40 / 900, 'position': 3.1}]
    transport = radish.MockTransport([(200, {'scope': radish.SCOPE}), (200, {'rows': rows})])
    engine = radish.Radish(radish.AccessTokenCredentials('SYNTHETIC-TOKEN-NOT-A-SECRET'), transport=transport,
                           today=date(2025, 3, 1))
    return engine.fetch_search_analytics(DEMO_PROPERTY, '2025-01-29', '2025-02-25', dimensions=('page',))


def _demo_ginger() -> Dict[str, Any]:
    import ginger
    from datetime import date
    rows = [('/rosas', '520', '110', '0.2115', '0'), ('/bodas', '310', '240', '0.7742', '18')]
    payload = {'dimensionHeaders': [{'name': 'landingPage'}],
               'metricHeaders': [{'name': m, 'type': 'TYPE_FLOAT' if m.endswith('Rate') else 'TYPE_INTEGER'}
                                 for m in ginger.BASE_METRICS],
               'rows': [{'dimensionValues': [{'value': r[0]}], 'metricValues': [{'value': v} for v in r[1:]]} for r in rows],
               'rowCount': len(rows), 'kind': 'analyticsData#runReport'}
    transport = ginger.MockTransport([(200, {'scope': ginger.SCOPE}), (200, payload)])
    engine = ginger.Ginger(ginger.AccessTokenCredentials('SYNTHETIC-TOKEN-NOT-A-SECRET'), transport=transport,
                           today=date(2025, 3, 1))
    return engine.fetch_landing_pages('123456', '2025-01-29', '2025-02-25')


def _demo_inspection() -> Dict[str, Any]:
    """Synthetic URL Inspection response (input), normalized by FrankenIndex's real loader."""
    from frankenindex import load_url_inspection
    acquired = _now() - timedelta(minutes=5)
    raw = {'inspectionResult': {'inspectionResultLink': 'https://search.google.com/search-console/inspect',
                                'indexStatusResult': {'verdict': 'PASS', 'coverageState': 'Submitted and indexed',
                                                      'robotsTxtState': 'ALLOWED', 'indexingState': 'INDEXING_ALLOWED',
                                                      'pageFetchState': 'SUCCESSFUL',
                                                      'lastCrawlTime': (acquired - timedelta(days=20)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                                      'googleCanonical': DEMO_SITE + '/rosas',
                                                      'userCanonical': DEMO_SITE + '/rosas'}}}
    return load_url_inspection(raw, DEMO_SITE + '/rosas', DEMO_PROPERTY, acquired)

# ------------------------------------------------------------------ station adapters
DATE = (str, True, 10)


class Stations:
    """Thin adapters: validate the request, call the real module, return its result unchanged."""

    def __init__(self, sandbox: Sandbox, allow_live: bool = False):
        self.sandbox, self.allow_live = sandbox, allow_live
        self.secret = secrets.token_bytes(32)   # FrankenFix HMAC key: in memory only, never returned or logged
        self.workspaces: Dict[str, Dict[str, Any]] = {}

    def _live(self) -> None:
        if not self.allow_live:
            raise ApiError(403, 'LIVE_ACQUISITION_DISABLED')

    # ROOTS -----------------------------------------------------------------
    def roots(self, source: str, body) -> Dict[str, Any]:
        b = _check(body, {'mode': (str, True, 20), 'site_url': (str, False, 200), 'property_id': (str, False, 20),
                          'start_date': (str, False, 10), 'end_date': (str, False, 10), 'url': (str, False, 2048)})
        if b['mode'] == 'offline_example':
            result = {'radish': _demo_radish, 'ginger': _demo_ginger, 'mandrake': _demo_mandrake}[source]()
            return {'mode': 'OFFLINE_SYNTHETIC_TRANSPORT', 'label': SYNTHETIC, 'result': result}
        if b['mode'] != 'live':
            raise ApiError(400, 'INVALID_FIELD_MODE')
        self._live()
        if source == 'radish':
            import radish
            result = radish.Radish(radish.load_credentials()).fetch_search_analytics(
                b.get('site_url'), b.get('start_date'), b.get('end_date'), dimensions=('query', 'page'))
        elif source == 'ginger':
            import ginger
            result = ginger.Ginger(ginger.load_credentials()).fetch_landing_pages(
                b.get('property_id'), b.get('start_date'), b.get('end_date'))
        else:
            from mandrake import Mandrake
            result = Mandrake().inspect(b.get('url'))
        return {'mode': 'LIVE', 'label': 'LIVE_ACQUISITION_RESULT', 'result': result}

    # ANALYTICS LAB ----------------------------------------------------------
    def sight(self, body) -> Dict[str, Any]:
        from frankensight import FrankenSight
        b = _check(body, {'source': (str, True, 4), 'csv': (str, True, MAX_CSV)})
        if b['source'] not in ('AUTO', 'GSC', 'GA4'):
            raise ApiError(400, 'INVALID_FIELD_SOURCE')
        return FrankenSight().analyze_csv(self.sandbox.write_upload(b['csv']), b['source'])

    def hybrid(self, body) -> Dict[str, Any]:
        from frankensight import FrankenSight
        b = _check(body, {'gsc_csv': (str, True, MAX_CSV), 'ga4_csv': (str, True, MAX_CSV),
                          'website_origin': (str, False, 200)})
        fs = FrankenSight()
        gsc = fs.load_csv(self.sandbox.write_upload(b['gsc_csv']), 'GSC')
        ga4 = fs.load_csv(self.sandbox.write_upload(b['ga4_csv']), 'GA4')
        config = {'website_origin': b['website_origin']} if b.get('website_origin') else None
        return FrankenSight().analyze_hybrid(gsc['records'], ga4['records'], config)

    def temporal(self, body) -> Dict[str, Any]:
        from frankentemporal import FrankenTemporal
        b = _check(body, {'previous_csv': (str, True, MAX_CSV), 'current_csv': (str, True, MAX_CSV),
                          'source': (str, True, 4), 'previous_period': (dict, False, 200), 'current_period': (dict, False, 200)})
        if b['source'] not in ('AUTO', 'GSC', 'GA4'):
            raise ApiError(400, 'INVALID_FIELD_SOURCE')
        config = {k: b[k] for k in ('previous_period', 'current_period') if k in b} or None
        return FrankenTemporal().compare_csv(self.sandbox.write_upload(b['previous_csv']),
                                             self.sandbox.write_upload(b['current_csv']), b['source'], config)

    # INDEX LAB ---------------------------------------------------------------
    def index(self, body) -> Dict[str, Any]:
        from frankenindex import FrankenIndex, load_url_inspection
        b = _check(body, {'use_example': (bool, False, None), 'as_of': (str, False, 40), 'mandrake': ((dict, list), False, 1_500_000),
                          'radish': (dict, False, 1_000_000), 'url_inspections': (list, False, 200_000)})
        if b.get('use_example'):
            if set(b) - {'use_example'}:
                raise ApiError(400, 'EXAMPLE_OR_SUPPLIED_EVIDENCE_NOT_BOTH')
            report = FrankenIndex().diagnose(_now() + timedelta(minutes=1), mandrake=_demo_mandrake(),
                                             radish=_demo_radish(), inspections=[_demo_inspection()])
            return {'label': SYNTHETIC, 'report': report}
        inspections = []
        for item in b.get('url_inspections') or []:
            i = _check(item, {'response': (dict, True, 100_000), 'inspection_url': (str, True, 2048),
                              'site_url': (str, True, 200), 'acquired_at': (str, True, 40)})
            inspections.append(load_url_inspection(i['response'], i['inspection_url'], i['site_url'], i['acquired_at']))
        if not (b.get('mandrake') or b.get('radish') or inspections):
            raise ApiError(400, 'NO_EVIDENCE_SUPPLIED')
        report = FrankenIndex().diagnose(b.get('as_of') or _now(), mandrake=b.get('mandrake'), radish=b.get('radish'),
                                         inspections=inspections)
        return {'label': 'SUPPLIED_EVIDENCE', 'report': report}

    # OPERATING ROOM -----------------------------------------------------------
    def _workspace(self, token) -> Dict[str, Any]:
        entry = self.workspaces.get(token) if isinstance(token, str) and re.fullmatch(r'[0-9a-f]{32}', token) else None
        if entry is None:
            raise ApiError(404, 'WORKSPACE_NOT_FOUND')
        return entry

    def fix_workspace(self, body) -> Dict[str, Any]:
        from frankenfix import Workspace
        from frankenledger import FrankenLedger
        b = _check(body, {'html': (str, False, 200_000)})
        root = self.sandbox.new_dir('workspaces')
        os.makedirs(os.path.join(root, 'img'))
        with open(os.path.join(root, 'img', 'rosa.png'), 'xb') as handle:
            handle.write(_png(640, 480))
        with open(os.path.join(root, 'index.html'), 'x', encoding='utf-8', newline='') as handle:
            handle.write(b.get('html') or EXAMPLES['fix_html'])
        token = secrets.token_hex(16)
        ledger_dir = self.sandbox.new_dir('ledgers')
        self.workspaces[token] = {'ws': Workspace(root), 'ledger': FrankenLedger(os.path.join(ledger_dir, 'ledger.jsonl')),
                                  'plans': {}, 'executions': {}}
        return {'workspace': token, 'kind': 'SYNTHETIC_TEMPORARY_WORKSPACE', 'files': ['index.html', 'img/rosa.png'],
                'label': SYNTHETIC if not b.get('html') else 'USER_SUPPLIED_HTML_IN_SYNTHETIC_WORKSPACE'}

    def fix_file(self, body) -> Dict[str, Any]:
        b = _check(body, {'workspace': (str, True, 32)})
        entry = self._workspace(b['workspace'])
        data = entry['ws'].read('index.html', 'html')
        return {'rel_path': 'index.html', 'sha256': __import__('hashlib').sha256(data).hexdigest(),
                'content': data.decode('utf-8', 'replace')}

    def fix_audit(self, body) -> Dict[str, Any]:
        from frankenfix import audit_file, propose, apply
        b = _check(body, {'workspace': (str, True, 32), 'page_url': (str, False, 2048)})
        entry = self._workspace(b['workspace'])
        audit = audit_file(entry['ws'], 'index.html', b.get('page_url'))
        plan = propose(audit)
        entry['plans'][plan['plan_id']] = plan   # kept server-side: the browser never supplies a plan
        return {'audit': audit, 'plan': plan, 'dry_run': apply(plan, entry['ws'])}

    CONFIRM = 'APPLY TO SYNTHETIC WORKSPACE'

    def fix_apply(self, body) -> Dict[str, Any]:
        from frankenfix import authorize, apply
        b = _check(body, {'workspace': (str, True, 32), 'plan_id': (str, True, 40), 'repair_ids': (list, True, 50),
                          'accept_layout_risk': (bool, False, None), 'confirm': (str, True, 40)})
        if b['confirm'] != self.CONFIRM:
            raise ApiError(403, 'EXPLICIT_CONFIRMATION_REQUIRED')
        entry = self._workspace(b['workspace'])
        plan = entry['plans'].get(b['plan_id'])
        if plan is None:
            raise ApiError(404, 'PLAN_NOT_FOUND')
        if not all(isinstance(r, str) and len(r) <= 40 for r in b['repair_ids']):
            raise ApiError(400, 'INVALID_FIELD_REPAIR_IDS')
        now = _now()
        authorization = authorize(plan, b['repair_ids'], 'frankenface-operator', self.secret, 600, now,
                                  accept_layout_risk=b.get('accept_layout_risk') is True)
        report = apply(plan, entry['ws'], authorization, self.secret, 'APPLY', entry['ledger'], now)
        entry['executions'][plan['plan_id']] = report   # the signed receipt stays on the server
        shown = {k: v for k, v in report.items() if k != 'receipt'}
        return {'execution': shown, 'ledger_integrity': entry['ledger'].verify_integrity(),
                'authorization': {k: authorization['record'][k] for k in ('repair_ids', 'expires_at', 'layout_risk_accepted',
                                                                           'visual_verification')}}

    def fix_rollback(self, body) -> Dict[str, Any]:
        from frankenfix import rollback
        b = _check(body, {'workspace': (str, True, 32), 'plan_id': (str, True, 40)})
        entry = self._workspace(b['workspace'])
        report = entry['executions'].get(b['plan_id'])
        if report is None:
            raise ApiError(404, 'EXECUTION_NOT_FOUND')
        result = rollback(report, entry['ws'], entry['ledger'], self.secret)
        return {'rollback': result, 'ledger_integrity': entry['ledger'].verify_integrity()}

    # PRIVACY VAULT -------------------------------------------------------------
    def shield(self, body) -> Dict[str, Any]:
        from frankenshield import FrankenShield
        b = _check(body, {'report': (dict, True, 1_500_000), 'protected_domains': (list, True, 20),
                          'protected_terms': (list, False, 50), 'preserve_exact_metrics': (bool, False, None)})
        if not all(isinstance(x, str) and len(x) <= 200 for x in b['protected_domains'] + (b.get('protected_terms') or [])):
            raise ApiError(400, 'INVALID_PROTECTED_VALUES')
        shield = FrankenShield(b['protected_domains'], b.get('protected_terms'),
                               preserve_exact_metrics=b.get('preserve_exact_metrics', True))
        shared = shield.anonymize_report(b['report'])
        shield.verify_no_leaks(shared)   # independent re-verification of the final payload (raises on failure)
        return {'shared': shared, 'verified_by': 'FrankenShield.verify_no_leaks',
                'limitations': shared.get('anonymization', {})}

    # PUBLISHING STUDIO -----------------------------------------------------------
    def axe_image(self, body) -> Dict[str, Any]:
        from frankenaxe import og_image
        b = _check(body, {'title': (str, True, 300), 'subtitle': (str, False, 200), 'slug': (str, True, 80),
                          'background': (str, False, 30), 'foreground': (str, False, 30), 'accent': (str, False, 30)})
        directory = self.sandbox.new_dir('artifacts')
        colors = {k: b[k] for k in ('background', 'foreground', 'accent') if k in b}
        result = og_image(b['title'], b['slug'], directory, subtitle=b.get('subtitle'), **colors)
        token = self.sandbox.register_artifact(result['path'], b['slug'] + '.png')
        return {'artifact_id': token, 'preview_url': f'/api/artifact/{token}', 'download_url': f'/api/artifact/{token}?download=1',
                'width': result['width'], 'height': result['height'], 'title_lines': result['title_lines'],
                'title_font_size': result['title_font_size']}

    def axe_meta(self, body) -> Dict[str, Any]:
        from frankenaxe import og_meta_tags
        b = _check(body, {'title': (str, True, 300), 'description': (str, True, 500), 'page_url': (str, True, 2048),
                          'image_url': (str, True, 2048), 'image_alt': (str, True, 420), 'site_name': (str, False, 100),
                          'twitter_site': (str, False, 16)})
        return {'html': og_meta_tags(**b)}

    def axe_tldr(self, body) -> Dict[str, Any]:
        from frankenaxe import quotable_tldr
        b = _check(body, {'topic': (str, True, 120), 'facts': (list, True, 50), 'references': (dict, True, 50_000)})
        return quotable_tldr(b['topic'], b['facts'], b['references'])

# ------------------------------------------------------------------ HTTP layer
CATEGORY_RE = re.compile(r'[A-Z][A-Z0-9_]{0,99}')
STATION_ROUTES = {'/api/roots/radish': lambda s, b: s.roots('radish', b), '/api/roots/ginger': lambda s, b: s.roots('ginger', b),
                  '/api/roots/mandrake': lambda s, b: s.roots('mandrake', b), '/api/sight/analyze': Stations.sight,
                  '/api/sight/hybrid': Stations.hybrid, '/api/temporal/compare': Stations.temporal,
                  '/api/index/diagnose': Stations.index, '/api/fix/workspace': Stations.fix_workspace,
                  '/api/fix/audit': Stations.fix_audit, '/api/fix/apply': Stations.fix_apply,
                  '/api/fix/rollback': Stations.fix_rollback, '/api/fix/file': Stations.fix_file,
                  '/api/shield/export': Stations.shield, '/api/axe/image': Stations.axe_image,
                  '/api/axe/meta': Stations.axe_meta, '/api/axe/tldr': Stations.axe_tldr}


def _module_error(exc: Exception) -> Optional[ApiError]:
    """Module exceptions already carry fixed categories; anything else is reported as INTERNAL_ERROR."""
    from radish import RadishError
    from ginger import GingerError
    from mandrake import MandrakeError
    from frankenindex import FrankenIndexError
    from frankenfix import FrankenFixError
    from frankenaxe import FrankenAxeError
    from frankenshield import ShieldInputError, PrivacyLeakError
    if isinstance(exc, PrivacyLeakError):
        return ApiError(422, 'PRIVACY_VERIFICATION_FAILED')
    if isinstance(exc, (RadishError, GingerError, MandrakeError, FrankenIndexError, FrankenFixError, FrankenAxeError,
                        ShieldInputError)):
        category = getattr(exc, 'category', '')
        return ApiError(422, category if isinstance(category, str) and CATEGORY_RE.fullmatch(category) else 'MODULE_ERROR')
    return None


class FrankenFaceHandler(BaseHTTPRequestHandler):
    frankenloop: Optional[FrankenLoop] = None
    stations: Optional[Stations] = None
    server_version, sys_version = 'FrankenFace/0.1', ''

    def log_message(self, format, *args):
        sys.stderr.write(f"[FrankenFace] {format % args}\n")

    def _send(self, status: int, body: bytes, content_type: str, extra: Optional[Dict[str, str]] = None):
        self.send_response(status)
        for key, value in {**SECURITY_HEADERS, **(extra or {})}.items():
            self.send_header(key, value)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json_response(self, status: int, data: Dict[str, Any]):
        self._send(status, json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'), 'application/json; charset=utf-8')

    def send_error_json(self, status: int, category: str):
        self.send_json_response(status, {'error': 'Request rejected', 'category': category, 'status': status})

    def _gate(self):
        """DNS-rebinding and cross-site protection: exact Host, same-origin Origin, same-origin fetch metadata."""
        allowed = self.server.allowed_hosts
        if self.headers.get('Host') not in allowed:
            raise ApiError(403, 'HOST_NOT_ALLOWED')
        origin = self.headers.get('Origin')
        if origin is not None and origin not in {'http://' + h for h in allowed}:
            raise ApiError(403, 'ORIGIN_NOT_ALLOWED')
        site = self.headers.get('Sec-Fetch-Site')
        if site is not None and site not in ('same-origin', 'none'):
            raise ApiError(403, 'CROSS_SITE_REQUEST')

    def _json_body(self):
        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if ctype != 'application/json':
            raise ApiError(415, 'JSON_CONTENT_TYPE_REQUIRED')
        if self.headers.get('Transfer-Encoding'):
            raise ApiError(411, 'CONTENT_LENGTH_REQUIRED')
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise ApiError(411, 'CONTENT_LENGTH_REQUIRED') from None
        if length < 0 or length > MAX_BODY:
            self.close_connection = True
            raise ApiError(413, 'BODY_TOO_LARGE')
        try:
            return json.loads(self.rfile.read(length).decode('utf-8'),
                              parse_constant=lambda c: (_ for _ in ()).throw(ValueError('non-finite')))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise ApiError(400, 'INVALID_JSON') from None

    # existing FrankenLoop workflow (same behaviour, stricter validation, sanitized errors)
    def _evaluate(self, body):
        b = _check(body, {'context_key': (str, True, 200), 'title': (str, True, 300), 'target_keyword': (str, True, 100),
                          'early_exit_threshold': ((int, float), False, None)})
        threshold = float(b.get('early_exit_threshold', 0.80))
        if not 0.0 <= threshold <= 1.0:
            raise ApiError(400, 'INVALID_FIELD_EARLY_EXIT_THRESHOLD')
        return self.frankenloop.evaluate(context_key=b['context_key'], title=b['title'],
                                         target_keyword=b['target_keyword'], early_exit_threshold=threshold)

    def _verify(self, body):
        b = _check(body, {'decision_id': (str, True, 64), 'proposed_title': (str, True, 300)})
        return self.frankenloop.verify_candidate(decision_id=b['decision_id'], proposed_title=b['proposed_title'])

    def _outcome(self, body):
        b = _check(body, {'decision_id': (str, True, 64), 'outcome': (str, True, 10), 'evidence': (dict, True, 5000)})
        if b['outcome'] not in ('SUCCESS', 'FAILURE'):
            raise ApiError(400, 'INVALID_FIELD_OUTCOME')
        return self.frankenloop.record_outcome(decision_id=b['decision_id'], outcome=b['outcome'], evidence=b['evidence'])

    def _dispatch(self, run, not_found: str = 'NOT_FOUND'):
        try:
            self.send_json_response(200, run())
        except ApiError as exc:
            self.send_error_json(exc.status, exc.category)
        except Exception as exc:
            mapped = _module_error(exc)
            if mapped is not None:
                self.send_error_json(mapped.status, mapped.category)
            elif isinstance(exc, ValueError):   # FrankenLoop / FrankenSight validation: text is never echoed
                if not_found == 'NOT_FOUND':
                    self.send_error_json(400, 'INVALID_REQUEST')
                else:
                    self.send_error_json(404, not_found)
            else:
                self.log_message('internal error type=%s', type(exc).__name__)
                self.send_error_json(500, 'INTERNAL_ERROR')

    def do_GET(self):
        try:
            self._gate()
        except ApiError as exc:
            return self.send_error_json(exc.status, exc.category)
        parsed = urlparse(self.path)
        if parsed.path in ALLOWED_STATIC_FILES:
            return self._static(ALLOWED_STATIC_FILES[parsed.path])
        if parsed.path == '/api/examples':
            return self.send_json_response(200, EXAMPLES)
        if parsed.path == '/api/report':
            ids = parse_qs(parsed.query).get('decision_id', [''])
            if not re.fullmatch(r'[A-Za-z0-9-]{1,64}', ids[0]):
                return self.send_error_json(400, 'INVALID_FIELD_DECISION_ID')
            return self._dispatch(lambda: self.frankenloop.get_decision_report(ids[0]), 'DECISION_NOT_FOUND')
        if parsed.path.startswith('/api/artifact/'):
            return self._artifact(parsed.path[len('/api/artifact/'):], parse_qs(parsed.query).get('download') == ['1'])
        self.send_error_json(404, 'NOT_FOUND')

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            self._gate()
            if path not in STATION_ROUTES and path not in ('/api/evaluate', '/api/verify', '/api/outcome'):
                raise ApiError(404, 'NOT_FOUND')
            body = self._json_body()
        except ApiError as exc:
            return self.send_error_json(exc.status, exc.category)
        if path == '/api/evaluate':
            return self._dispatch(lambda: self._evaluate(body))
        if path == '/api/verify':
            return self._dispatch(lambda: self._verify(body), 'DECISION_NOT_FOUND')
        if path == '/api/outcome':
            return self._dispatch(lambda: self._outcome(body), 'DECISION_NOT_FOUND')
        self._dispatch(lambda: STATION_ROUTES[path](self.stations, body))

    def _method_not_allowed(self):
        self.send_error_json(405, 'METHOD_NOT_ALLOWED')

    do_OPTIONS = do_PUT = do_DELETE = do_PATCH = _method_not_allowed

    def _static(self, filename: str):
        path = os.path.join(BASE_DIR, filename)
        try:
            with open(path, 'rb') as handle:
                content = handle.read()
        except OSError:
            return self.send_error_json(404, 'NOT_FOUND')
        self._send(200, content, MIME_TYPES[os.path.splitext(filename)[1]])

    def _artifact(self, token: str, download: bool):
        """Only files created and registered by this server; nothing else is downloadable."""
        entry = self.stations.sandbox.artifact(token)
        root = self.stations.sandbox.root
        if entry is None or os.path.commonpath([root, os.path.realpath(entry['path'])]) != root:
            return self.send_error_json(404, 'ARTIFACT_NOT_FOUND')
        with open(entry['path'], 'rb') as handle:
            data = handle.read()
        extra = {'Content-Disposition': f'attachment; filename="{entry["filename"]}"'} if download else {}
        self._send(200, data, 'image/png', extra)


class FrankenFaceServer(HTTPServer):
    """Single-threaded, loopback only. The Host allowlist is derived from the bound port."""

    def __init__(self, port: int, handler=FrankenFaceHandler):
        super().__init__(('127.0.0.1', port), handler)
        bound = self.server_address[1]
        self.allowed_hosts = {f'127.0.0.1:{bound}', f'localhost:{bound}'}


def run_server(port: int = 8080, db_path: str = 'frankenjoy_memory.db', ledger_path: str = 'frankenjoy_ledger.jsonl',
               allow_live: bool = False):
    sandbox = Sandbox()
    frankenloop = None
    try:
        frankenloop = FrankenLoop(db_path, ledger_path)
        FrankenFaceHandler.frankenloop = frankenloop
        FrankenFaceHandler.stations = Stations(sandbox, allow_live)
        server = FrankenFaceServer(port)
        print(f"[FrankenFace] http://127.0.0.1:{server.server_address[1]}  (loopback only; live acquisition "
              f"{'ENABLED' if allow_live else 'disabled'})")
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[FrankenFace] Shutting down...")
    finally:
        if frankenloop:
            frankenloop.close()
        sandbox.cleanup()

# ------------------------------------------------------------------ integration smoke test
def _smoke() -> int:
    import http.client
    import socket as _socket
    import threading
    from unittest.mock import patch
    tmp, blocked, state, ready = tempfile.mkdtemp(prefix='frankenface-test-'), [], {'sandbox': Sandbox()}, threading.Event()
    original = _socket.socket.connect

    def guarded(self, address):
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', 'localhost', '::1'):
            return original(self, address)
        blocked.append('external')
        raise ConnectionRefusedError('external network disabled in the smoke test')

    def serve():   # FrankenLoop's SQLite connection must live in the serving thread
        loop = FrankenLoop(os.path.join(tmp, 'memory.db'), os.path.join(tmp, 'ledger.jsonl'))
        FrankenFaceHandler.frankenloop, FrankenFaceHandler.stations = loop, Stations(state['sandbox'])
        state['server'] = FrankenFaceServer(0)
        ready.set()
        try:
            state['server'].serve_forever(poll_interval=0.05)
        finally:
            loop.close()

    checks = []

    def check(name, fn):
        try:
            fn()
            checks.append((name, 'PASS', ''))
        except Exception as exc:
            checks.append((name, 'FAIL', f'{type(exc).__name__}: {exc}'))

    with patch('socket.socket.connect', guarded):
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        ready.wait(15)
        port = state['server'].server_address[1]
        host = f'127.0.0.1:{port}'

        def req(method, path, body=None, headers=None):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
            h = {'Host': host, **(headers or {})}
            data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
            if data is not None:
                h.setdefault('Content-Type', 'application/json')
            conn.request(method, path, body=data, headers=h)
            resp = conn.getresponse()
            payload = resp.read()
            conn.close()
            if (resp.getheader('Content-Type') or '').startswith('application/json'):
                payload = json.loads(payload)
            return resp.status, payload, resp

        def security():
            status, body, resp = req('GET', '/')
            assert status == 200 and b'FRANKENJOY' in body and "default-src 'self'" in resp.getheader('Content-Security-Policy')
            assert resp.getheader('Access-Control-Allow-Origin') is None, 'wildcard CORS still present'
            assert req('GET', '/', headers={'Host': 'evil.example'})[1]['category'] == 'HOST_NOT_ALLOWED'
            assert req('POST', '/api/axe/tldr', {}, {'Origin': 'http://evil.example'})[1]['category'] == 'ORIGIN_NOT_ALLOWED'
            assert req('POST', '/api/axe/tldr', {}, {'Sec-Fetch-Site': 'cross-site'})[1]['category'] == 'CROSS_SITE_REQUEST'
            assert req('OPTIONS', '/api/evaluate')[0] == 405
            assert req('POST', '/api/axe/tldr', b'{}', {'Content-Type': 'text/plain'})[1]['category'] == 'JSON_CONTENT_TYPE_REQUIRED'
            assert req('POST', '/api/axe/tldr', b'{}', {'Content-Length': str(MAX_BODY + 1)})[0] == 413
            assert req('POST', '/api/axe/tldr', b'{bad json')[1]['category'] == 'INVALID_JSON'
            assert req('POST', '/api/axe/tldr', {'topic': 't', 'facts': [], 'references': {}, 'path': '/etc'})[1]['category'] == 'UNKNOWN_FIELD'
            for path in ('/api/artifact/../frankenface.py', '/api/artifact/' + '0' * 32, '/frankenface.py', '/../ledger'):
                assert req('GET', path)[0] == 404, path

        def reasoning():
            status, d, _ = req('POST', '/api/evaluate', {'context_key': 'smoke', 'title': 'Best SEO Tips for Digital Marketing Success in 2026',
                                                         'target_keyword': 'SEO Tips', 'early_exit_threshold': 0.8})
            assert status == 200 and d['reasoning_method'] == 'DETERMINISTIC' and d['decision_id'], d.get('category')
            status, v, _ = req('POST', '/api/verify', {'decision_id': d['decision_id'], 'proposed_title': 'SEO Tips for 2026 Success'})
            assert status == 200 and v['structural_verification'] in ('TESTED', 'FAILED', 'UNVERIFIED')
            status, r, _ = req('GET', '/api/report?decision_id=' + d['decision_id'])
            assert status == 200 and r['decision']['outcome'] == 'PENDING' and r['ledger_events']
            assert req('GET', '/api/report?decision_id=missing-id')[1]['category'] == 'DECISION_NOT_FOUND'
            assert req('POST', '/api/evaluate', {'context_key': 'x', 'title': 't', 'target_keyword': 'k',
                                                 'early_exit_threshold': True})[0] == 400

        def roots():
            for source, path in (('radish', ('metadata', 'status')), ('ginger', ('metadata', 'status')), ('mandrake', ('acquisition_status',))):
                status, d, _ = req('POST', f'/api/roots/{source}', {'mode': 'offline_example'})
                value = d['result']
                for key in path:
                    value = value[key]
                assert status == 200 and d['mode'] == 'OFFLINE_SYNTHETIC_TRANSPORT', (source, d.get('category'))
                assert value in ('COMPLETE_AS_REPORTED_BY_API', 'SUCCESS'), (source, value)
                assert 'SYNTHETIC-TOKEN' not in json.dumps(d), 'credential echoed'
                assert req('POST', f'/api/roots/{source}', {'mode': 'live'})[1]['category'] == 'LIVE_ACQUISITION_DISABLED'

        examples = {}

        def analytics():
            examples.update(req('GET', '/api/examples')[1])
            assert examples['label'] == SYNTHETIC
            status, gsc, _ = req('POST', '/api/sight/analyze', {'source': 'GSC', 'csv': examples['gsc_current_csv']})
            assert status == 200 and 'summary' in gsc and 'findings' in gsc, gsc.get('category')
            status, ga4, _ = req('POST', '/api/sight/analyze', {'source': 'GA4', 'csv': examples['ga4_csv']})
            assert status == 200 and 'summary' in ga4, ga4.get('category')
            status, hybrid, _ = req('POST', '/api/sight/hybrid', {'gsc_csv': examples['gsc_current_csv'], 'ga4_csv': examples['ga4_csv'],
                                                                  'website_origin': DEMO_SITE})
            assert status == 200 and 'summary' in hybrid, hybrid.get('category')
            status, temporal, _ = req('POST', '/api/temporal/compare', {'previous_csv': examples['gsc_previous_csv'],
                                                                        'current_csv': examples['gsc_current_csv'], 'source': 'GSC',
                                                                        'previous_period': examples['previous_period'],
                                                                        'current_period': examples['current_period']})
            assert status == 200 and 'summary' in temporal and temporal['findings'], temporal.get('category')
            examples['sight_report'] = gsc

        def index_lab():
            status, d, _ = req('POST', '/api/index/diagnose', {'use_example': True})
            assert status == 200 and d['report']['summary']['structural_verification'] == 'PASSED', d.get('category')
            codes = {f['code'] for f in d['report']['findings']}
            assert 'IDX-TIX-002' in codes, codes   # computed by FrankenIndex from the synthetic noindex header
            assert req('POST', '/api/index/diagnose', {})[1]['category'] == 'NO_EVIDENCE_SUPPLIED'

        def operating_room():
            ws = req('POST', '/api/fix/workspace', {})[1]['workspace']
            before = req('POST', '/api/fix/file', {'workspace': ws})[1]
            status, audit, _ = req('POST', '/api/fix/audit', {'workspace': ws})
            plan = audit['plan']
            deterministic = [i['repair_id'] for i in plan['items'] if i['class'] == 'DETERMINISTIC']
            # fixture: one byte-identical duplicate <title> and two <img> without dimensions -> 3 deterministic repairs
            assert status == 200 and len(deterministic) == 3, [(i['code'], i['class']) for i in plan['items']]
            assert audit['dry_run']['status'] == 'DRY_RUN_COMPLETED' and audit['dry_run']['writes_performed'] == 0
            assert req('POST', '/api/fix/file', {'workspace': ws})[1]['sha256'] == before['sha256'], 'dry run wrote'
            body = {'workspace': ws, 'plan_id': plan['plan_id'], 'repair_ids': deterministic, 'accept_layout_risk': True}
            assert req('POST', '/api/fix/apply', {**body, 'confirm': 'yes'})[1]['category'] == 'EXPLICIT_CONFIRMATION_REQUIRED'
            assert req('POST', '/api/fix/apply', {**body, 'accept_layout_risk': False, 'confirm': Stations.CONFIRM})[1]['category'] == \
                'LAYOUT_RISK_NOT_ACCEPTED'
            status, applied, _ = req('POST', '/api/fix/apply', {**body, 'confirm': Stations.CONFIRM})
            assert status == 200 and applied['execution']['status'] == 'COMPLETED' and applied['ledger_integrity']['valid']
            assert 'receipt' not in applied['execution'] and applied['execution']['outcome_verification'] == 'UNVERIFIED'
            after = req('POST', '/api/fix/file', {'workspace': ws})[1]
            assert after['content'].count('width="640" height="480"') == 2 and after['content'].count('<title>') == 1
            status, rb, _ = req('POST', '/api/fix/rollback', {'workspace': ws, 'plan_id': plan['plan_id']})
            assert status == 200 and rb['rollback']['status'] == 'ROLLBACK_COMPLETED', rb
            assert req('POST', '/api/fix/file', {'workspace': ws})[1]['sha256'] == before['sha256']
            assert req('POST', '/api/fix/audit', {'workspace': 'f' * 32})[1]['category'] == 'WORKSPACE_NOT_FOUND'

        def privacy():
            status, d, _ = req('POST', '/api/shield/export', {'report': examples['sight_report'], 'protected_domains': ['rosas-joy-demo.co'],
                                                              'protected_terms': ['brand:Rosas Joy']})
            assert status == 200 and 'rosas-joy-demo' not in json.dumps(d['shared']), d.get('category')
            assert d['limitations']['reidentification_risk'] == 'NOT_ELIMINATED'
            assert req('POST', '/api/shield/export', {'report': {}, 'protected_domains': ['bad domain']})[0] == 422

        def publishing():
            status, img, _ = req('POST', '/api/axe/image', {'title': 'Rosas rojas para San Valentín', 'slug': 'rosas-rojas',
                                                            'subtitle': 'Synthetic demo', 'accent': '#c59b51'})
            assert status == 200, img.get('category')
            status, png, resp = req('GET', img['preview_url'])
            assert status == 200 and png[:8] == b'\x89PNG\r\n\x1a\n' and int.from_bytes(png[16:20], 'big') == 1200 \
                and int.from_bytes(png[20:24], 'big') == 630 and resp.getheader('Content-Type') == 'image/png'
            assert 'attachment' in (req('GET', img['download_url'])[2].getheader('Content-Disposition') or '')
            assert req('POST', '/api/axe/image', {'title': 't', 'slug': '../x'})[1]['category'] == 'INVALID_SLUG'
            meta = req('POST', '/api/axe/meta', {'title': 'Rosas "<b>"', 'description': 'A & B', 'page_url': DEMO_SITE + '/rosas',
                                                 'image_url': DEMO_SITE + '/og.png', 'image_alt': 'Red roses'})[1]['html']
            assert '&lt;b&gt;' in meta and '<b>' not in meta and 'og:image:alt' in meta
            tldr = req('POST', '/api/axe/tldr', examples['tldr'])[1]
            assert tldr['status'] == 'SUPPORTED_BY_SUPPLIED_EVIDENCE' and tldr['facts_used'] == 2 and 'best florist' not in tldr['text']
            empty = req('POST', '/api/axe/tldr', {'topic': 'Rosas', 'facts': [], 'references': {}})[1]
            assert empty['status'] == 'INSUFFICIENT_EVIDENCE' and empty['text'] is None

        for name, fn in (('security gates', security), ('reasoning workflow', reasoning), ('roots offline', roots),
                         ('analytics lab', analytics), ('index lab', index_lab), ('operating room', operating_room),
                         ('privacy vault', privacy), ('publishing studio', publishing)):
            check(name, fn)
        check('no external network', lambda: (lambda: None)() if not blocked else (_ for _ in ()).throw(AssertionError(blocked)))
        state['server'].shutdown()
        thread.join(10)
        state['server'].server_close()
    state['sandbox'].cleanup()
    shutil.rmtree(tmp, ignore_errors=True)
    for name, status, detail in checks:
        print(f'{status}  {name}' + (f'  -> {detail}' if detail else ''))
    failed = [c for c in checks if c[1] != 'PASS']
    print(f'\n{len(checks) - len(failed)}/{len(checks)} integration checks PASS (real HTTP on 127.0.0.1, synthetic data)')
    return 1 if failed else 0


if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == '--server':
        port = int(args[args.index('--port') + 1]) if '--port' in args else 8080
        run_server(port=port, allow_live='--allow-live' in args)
        sys.exit(0)
    sys.exit(_smoke())
