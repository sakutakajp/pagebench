"""Only the original, committed document may observe one exact history API notification."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import producer
from authority import require
from event_evidence import project
from local_measure import LocalMeasure, PercentFixture, PercentMemory
from measure import DOC
from owned import ident
from runtime import Stop

METHOD = 'Page.navigatedWithinDocument'
BASE_RECEIPT = producer.fixture_receipt

def url_class(value):
    if not isinstance(value, str) or not value or len(value) > 8192:
        return 'INVALID'
    if not value.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in value) or '\\' in value:
        return 'OTHER'
    if value == DOC:
        return 'EXACT'
    if value.startswith(DOC + '#'):
        return 'FRAGMENT_ONLY'
    if value.startswith(DOC + '?'):
        return 'QUERY_CHANGED'
    try:
        u = urlsplit(value)
        if u.username is not None or u.password is not None or not u.hostname:
            return 'OTHER'
        if u.scheme != 'https' or u.hostname != urlsplit(DOC).hostname or u.port not in (443,None):
            return 'ORIGIN_CHANGED'
        if u.path != urlsplit(DOC).path:
            return 'PATH_CHANGED'
    except ValueError:
        return 'OTHER'
    return 'OTHER'  # Nonidentical authority spelling is never accepted.

class HistoryEvents:
    command_binding = None
    frame_binding = None
    frame_recommitted = False

    def document_identity(self):
        return (self.owner.page, self.owner.context, self.session, self.frame_key, self.loader)

    def navigate(self, url):
        result = super().navigate(url)  # checks the command reply against the observed top loader
        if url == DOC:
            self.command_binding = self.document_identity()
        return result

    def proof(self, p, s, log_size):
        kind = p.get('navigationType')
        detail = dict(navigationType=kind if kind in ('historyApi','fragment','other') else 'OTHER',
                      urlRelation=url_class(p.get('url')))
        a = self.owner
        binding = self.document_identity()
        n = getattr(self, 'first_html_id', None)
        doc = self.resources.get(n, {})
        h = doc.get('handle')
        html = getattr(self, 'first_html', None)
        detail.update(
            shape=set(p) == {'navigationType','frameId','url'},
            pageOwner=all(ident(v) for v in binding) and self.r['page_bound'] is True
                and self.session == s == a.session == a.attached.get(a.page)
                and a.rows.get(a.page) == 'page' and a.page in a.created and a.granted is True
                and not a.creating and not a.closing and not a.detached and not a.destroyed,
            initialDocument=self.command_binding == self.frame_binding == binding
                and not self.frame_recommitted and self.navigation == DOC and a.urls == {DOC} and self.initial_loader != self.loader
                and p.get('frameId') == self.frame_key,
            active=self.role == 'MEASURE' and self.tally.get('stage') == 'NAVIGATION'
                and self.trace_phase == 'ACTIVE' and getattr(self,'navigate_sent',False) is True
                and self.close_phase is None and not self.cut and self.source is not None,
            documentComplete=ident(n) and ident(h) and doc.get('network') == n
                and self.handle_ids.get(h) == n and h in self.broker_replies and h in self.closed_dispatch
                and doc.get('type') == doc.get('pauseType') == 'Document' and doc.get('url') == DOC
                and doc.get('method') == 'GET' and doc.get('mime') == 'text/html'
                and all(doc.get(k) is True for k in ('ack','response','finished'))
                and isinstance(html,bytes) and 0 < len(html) == doc.get('bytes') <= 262144
                and sha256(html).hexdigest() == doc.get('documentBodyDigest'),
            originalLog=len(self.log) == log_size + 1 and self.log[-1]['method'] == METHOD
                and self.log[-1]['params'] is p,
            first='sameDocument' not in self.tally and 'firstForeignEvent' not in self.tally)
        return detail

    def event(self, m, p, s):
        log_size = len(self.log)
        try:
            result = super().event(m, p, s)
        except Stop as exc:
            if exc.args != ('FOREIGN_EVENT',):
                raise
            row = project(self, exc, m, p, s)
            if m == METHOD and isinstance(p,dict):
                detail = self.proof(p,s,log_size)
                if (row['branch'] == 'OWNED_PAGE' and row['frame'] == row['sender'] == 'EXPECTED'
                        and detail['navigationType'] == 'historyApi' and detail['urlRelation'] == 'EXACT'
                        and all(v is True for k,v in detail.items() if k not in ('navigationType','urlRelation'))):
                    self.tally['sameDocument'] = detail
                    return
                row['sameDocument'] = detail
            self.tally.setdefault('firstForeignEvent',row)
            raise
        if m == 'Page.frameNavigated':
            f = p['frame']  # inspected by the inherited handler before reaching this point
            self.frame_recommitted |= self.frame_binding is not None
            self.frame_binding = (self.document_identity() if s == self.session and self.loader
                and f.get('id') == self.frame_key and f.get('loaderId') == self.loader
                and 'parentId' not in f and f.get('url') == DOC else None)
        return result

class HistoryPage(HistoryEvents, LocalMeasure):
    pass

class HistoryMemory(PercentMemory):
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(Path(__file__).with_name('fixture-source.mjs')),
            '--percent-fixture'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/')
        self.buf=bytearray()
        self.bound=False

class HistoryFixture(HistoryEvents, PercentFixture):
    broker_class = HistoryMemory

    def collect(self):
        super().collect()  # includes the original V4 audit and two-color isolated-world pixel test
        evidence = self.tally.get('sameDocument')
        require(evidence and evidence['navigationType']=='historyApi' and evidence['urlRelation']=='EXACT'
                and sum(e['method']==METHOD for e in self.artifacts['log'])==1,'LOCAL_FIXTURE')

def fixture_receipt(row, status):
    out = BASE_RECEIPT(row,status)
    t = row.get('producer') or {}
    for key in ('firstForeignEvent','sameDocument'):
        if key in t:
            out[key] = t[key]
    return out
