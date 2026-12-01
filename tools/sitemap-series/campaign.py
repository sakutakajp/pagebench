"""Immutable inputs for the first campaign. Each page gets a separate OS process and broker."""
from pathlib import Path
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
ORIGIN='https://staging.hirameki.dev'
PILOT=(3,1,51,42,205,0)
PARENT='59421df77351e7a0de650259c07d3ce4b2ec3e4b'
BRANCH='diag/sitemap-bound-pilot-once-20261201'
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
