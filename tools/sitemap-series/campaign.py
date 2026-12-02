"""Immutable inputs for the first campaign. Each page gets a separate OS process and broker."""
from pathlib import Path
import hashlib
import json
import os
import re

HERE=Path(__file__).resolve().parent
ORIGIN='https://staging.hirameki.dev'
PILOT=(3,1,51,42,205,0)
PILOT_BRANCH='diag/sitemap-pilot-branch-only-once-20261201'
PILOT_PARENT='cb981cc0358495567c1503cab97a0c7237f7f49f'
SELECTION=(205,195)
PARENT='49e63bac4003928057fab37dc9a4e82c4962c6ef'
BRANCH='diag/sitemap-signed107-ja-once-20261202'
WORKFLOW='.github/workflows/sitemap-bound-pilot-once-20261201.yml'
SUBJECT='measurement: use signed stable 107 for two frozen Japanese pages'
PLAN='5df89e043b1a6dc5d3014dcfff5c72fd1d4932953c280c9ee90855dd2d0b6600'
MANIFEST='68952dc981110ac65ed4e1820d39fa8c5fa8ccd4a095467756f0c7bb15ba1ab9'
XML='5bd7c94068273cd94c0a0ebc0ade31394a253034ca322c258a0a8f2816b4bc51'
SERIES='STAGING_BROKERED_MOBILE_SITEMAP_TEMPLATE_V1'
MAX_RUNS=100
# Only post-retirement presentation disagreements may leave the serial lane open.
CLEAN_FAILURES=frozenset(("HTML_HEADING","HTML_LOCALE","HTML_CANONICAL","RENDER_WITNESS","RENDER_GLYPHS"))
def digest(blob):return hashlib.sha256(blob).hexdigest()
def checked(condition,label):
    if not condition:raise ValueError(label)
def pinned(path,sha):
    raw=(HERE/path).read_bytes()
    checked(digest(raw)==sha,'INPUT_PIN')
    return raw
def target(index):
    pinned('evidence/sitemap.xml',XML)
    listing=json.loads(pinned('manifest.json',MANIFEST))
    rows=json.loads(pinned('plans/proposed.json',PLAN))['records']
    checked(type(index) is int and 0<=index<len(rows)==213 and len(listing['excluded_production'])==213,'PLAN_INDEX')
    row=rows[index];path=row['target'].removeprefix(ORIGIN)
    checked(re.fullmatch(r'/(?:(?:[a-z0-9_-]|%[0-9A-F]{2})+/)*',path) and row['index']==index and
            row['target']==ORIGIN+path and row['advertised']==listing['excluded_production'][index]=='https://hirameki.dev'+path,'MAPPING')
    return row
def binding(index,run,head):
    row=target(index)
    return dict(series=SERIES,manifest=MANIFEST,plan=PLAN,rawSitemap=XML,index=index,target=row['target'],
                source_template=row['sourceCandidates'][0]['blob'],attempt=1,run=run,head=head)


from signed_runtime import PROFILE, IDENTITY

def signed_binding(index,run,head):
    return {**binding(index,run,head), "series": PROFILE["series"], "packageSha256": PROFILE["package"],
            "assetsSha256": PROFILE["assets"], **IDENTITY}

def retirement_facts(row):
    shutdown = row.get('shutdown') or {}
    producer = row.get('producer') or {}
    return {
        'protocol': row.get('clean_protocol') is True,
        'dispose': all(shutdown.get(k) is True for k in ('disposeAck', 'contextsEmpty', 'inventoryEmpty', 'rootSelf')),
        'eof': shutdown.get('ack') is True and shutdown.get('eof') is True,
        'broker': all(row.get(k) is True for k in ('source_closed', 'source_removed')) and producer.get('brokerClosed') is True,
        'unit': row.get('unit_exit') == 'CLEAN' and row.get('unit_collected') is True,
        'root': row.get('root_removed') is True,
    }


def completed_retirement(receipt):
    evidence = receipt.get('retirement')
    return (receipt.get('clean') is True and isinstance(evidence, dict)
            and set(evidence) == {'protocol', 'dispose', 'eof', 'broker', 'unit', 'root'}
            and all(v is True for v in evidence.values()))


def refused_style(raw):
    # No URL parser normalization, network access, query decoding or raw value output.
    if not isinstance(raw, str) or len(raw) > 8192 or not raw.isascii():
        return 'OTHER'
    if any(ord(ch) < 33 or ord(ch) == 127 or ch in '#\\' for ch in raw):
        return 'OTHER'
    base = raw.partition('?')[0].split('/')
    if base == ['https:', '', 'fonts.googleapis.com', 'css2']:
        return 'HTTPS_GOOGLE_FONTS_API_CSS2'
    return 'OTHER'


def install_launch_check(service):
    """Retain push admission and pin every pilot input across this modifying child."""
    def admission():
        event = Path(os.environ["GITHUB_EVENT_PATH"])
        git = service.git
        if event.stat().st_size > 4_000_000 or not service.admitted(
                os.environ, json.loads(event.read_bytes()), git("rev-parse", "HEAD")):
            raise service.Stop("ADMISSION")
        if (git("show", "-s", "--format=%P") != PARENT or
                git("show", "-s", "--format=%s") != SUBJECT or
                git("status", "--porcelain", "--untracked-files=all")):
            raise service.Stop("ADMISSION")
        pinfile = "tools/sitemap-series/pins.json"
        previous = json.loads(git("show", PARENT + ":" + pinfile))
        current = json.loads(Path(pinfile).read_bytes())
        expected = (
            '.github/workflows/sitemap-bound-pilot-once-20261201.yml',
            'tools/foreign-event/controls.py',
            'tools/ja-font-roles/audit.mjs',
            'tools/loading-lifetime/closed_producer.py',
            'tools/loading-lifetime/protocol.py',
            'tools/page-capability/run.py',
            'tools/private-root-canary/runtime.py',
            'tools/quoted-source/fixture_checks.py',
            'tools/quoted-source/stage-audit.mjs',
            'tools/signed-stable/InRelease',
            'tools/signed-stable/Packages.gz',
            'tools/signed-stable/controls.py',
            'tools/signed-stable/google.gpg',
            'tools/signed-stable/profile.json',
            'tools/signed-stable/profile.mjs',
            'tools/signed-stable/runtime-assets.json',
            'tools/signed-stable/setup.py',
            'tools/signed-stable/verify.py',
            'tools/single-page-audit/audit.mjs',
            'tools/single-page-audit/single.py',
            'tools/sitemap-series/broker.mjs',
            'tools/sitemap-series/campaign.py',
            'tools/sitemap-series/controls.py',
            'tools/sitemap-series/jit.mjs',
            'tools/sitemap-series/jit.test.mjs',
            'tools/sitemap-series/native/cold.py',
            'tools/sitemap-series/native_closed.py',
            'tools/sitemap-series/plans/ja-history.json',
            'tools/sitemap-series/resume.py',
            'tools/sitemap-series/resume_controls.py',
            'tools/sitemap-series/runner.py',
            'tools/sitemap-series/runtime/audit.mjs',
            'tools/sitemap-series/runtime/measure.test.mjs',
            'tools/sitemap-series/signed_runtime.py',
            'tools/sitemap-series/signed_store.py',
            'tools/sitemap-series/store.py',
        )
        changes = set(expected)
        if (current.keys() != previous.keys() | changes or
                {k for k in current if previous.get(k) != current[k]} != changes or
                any(digest(Path(n).read_bytes()) != h for n,h in current.items())):
            raise service.Stop("ADMISSION")
        paths = set()
        for row in git("diff","--raw","--no-renames",PARENT,"HEAD").splitlines():
            meta,name = row.split("\t")
            before,after,_,_,status = meta.split()
            if (before,after,status) not in ((":100644","100644","M"),(":000000","100644","A")):
                raise service.Stop("ADMISSION")
            paths.add(name)
        if paths != changes | {pinfile}:
            raise service.Stop("ADMISSION")
    service.admission = admission
