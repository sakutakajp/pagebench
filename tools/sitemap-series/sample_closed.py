"""Hosted gate, between the four original controls and current-attempt JIT."""
import json
import shutil
import subprocess

from campaign import HERE, checked

CLOSED_SAMPLE_PIN = (258624,'a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a')
WITNESS = 'NATIVE_FETCH_XHR_PAGEBENCH_DEJAVU_V1'

def run(cold, svc, identity, directory):
    from runner import data, private, proof
    closed = dict(identity, pairWitness='OTHER_FETCH', inlineControl='CLOSED_JA_FONT_ROLES_AND_ENDPOINT')
    checked(json.loads((directory/'closed.json').read_bytes()) == closed,'JIT')
    node = shutil.which('node')
    program = str(HERE/'sample/memory.mjs')
    clean_env = {'PATH':'/usr/bin:/bin','LANG':'C'}

    class Memory(cold.ModuleLive):
        def __init__(self):
            self.child = subprocess.Popen([node,program],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,close_fds=True,cwd='/',env=clean_env)
            self.buf=bytearray()
            self.bound=False

    class Fixture(cold.ColdPage):
        preview_evidence_field="fixtureSample"
        sample_pin=CLOSED_SAMPLE_PIN
        broker_class=Memory
        def preview_expression(self):
            return "document.documentElement.dataset.sampleControl==='match'"

    row=svc.receipt()
    pages=[]
    def create(*args):
        page=Fixture(*args)
        page.witness='OTHER_FETCH'
        page.expected_binary=cold.prior.BINARY
        pages.append(page)
        return page
    svc.Wire=create
    svc.exercise(row)
    page,=pages
    checked(proof(row,page)==0 and len(page.resources)==2 and row['reads']==2 and
            page.presentation.get('fixtureSample') is True and 'novelPreview' not in page.presentation and
            any(f.get('isCustomFont') is True and f.get('glyphCount',0)>0 for f in page.heading_glyphs),'FONT_ROLE')
    cold.confirm_notice(row)
    fields=('operations','samplePauses','contentPauses','stylePauses','styleDocument','campaignOwner',
            'selectedSession','log','frame','loader','brokerDeliveries','pairedPrefetchViews','witness')
    payload=data({key:page.artifacts[key] for key in fields})
    checked(len(payload)<=1024*1024,'TRACE_BIND')
    audit=subprocess.run([node,program,'audit'],input=payload,stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,env=clean_env,cwd='/',timeout=10,close_fds=True)
    checked(audit.returncode==0,'TRACE_BIND')
    private(directory/'sample.json',data(dict(closed,sample=WITNESS)))
    return dict(sample=WITNESS,operations=2,cleanup=True)
