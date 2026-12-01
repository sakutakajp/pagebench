"""Immutable inputs for the first campaign. Each page gets a separate OS process and broker."""
from pathlib import Path
import hashlib
import json
import os
import re

HERE=Path(__file__).resolve().parent
ORIGIN='https://staging.hirameki.dev'
PILOT=(3,1,51,42,205,0)
PARENT='cb981cc0358495567c1503cab97a0c7237f7f49f'
BRANCH='diag/sitemap-pilot-branch-only-once-20261201'
WORKFLOW='.github/workflows/sitemap-bound-pilot-once-20261201.yml'
SUBJECT='measurement: bind six cold staging pilot pages to the frozen sitemap'
PLAN='5df89e043b1a6dc5d3014dcfff5c72fd1d4932953c280c9ee90855dd2d0b6600'
MANIFEST='68952dc981110ac65ed4e1820d39fa8c5fa8ccd4a095467756f0c7bb15ba1ab9'
XML='5bd7c94068273cd94c0a0ebc0ade31394a253034ca322c258a0a8f2816b4bc51'
SERIES='STAGING_BROKERED_MOBILE_SITEMAP_TEMPLATE_V1'
MAX_RUNS=60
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
        directory = "tools/sitemap-series/"
        changes = {WORKFLOW} | {directory + name for name in (
            "campaign.py", "native_closed.py", "native/cold.py", "jit.mjs", "jit.test.mjs")}
        pinfile = directory + "pins.json"
        # Exact modified regular files only. No addition, deletion, rename or mode change.
        raw = git("diff", "--raw", "--no-renames", PARENT, "HEAD").splitlines()
        paths = set()
        for row in raw:
            meta, name = row.split("\t")
            before, after, _, _, status = meta.split()
            if (before, after, status) != (":100644", "100644", "M"):
                raise service.Stop("ADMISSION")
            paths.add(name)
        current = json.loads(Path(pinfile).read_bytes())
        previous = json.loads(git("show", PARENT + ":" + pinfile))
        if (paths != changes | {pinfile} or current.keys() != previous.keys() or
                {n for n in previous if current[n] != previous[n]} != changes or
                any(digest(Path(n).read_bytes()) != h for n, h in current.items())):
            raise service.Stop("ADMISSION")

    service.admission = admission
