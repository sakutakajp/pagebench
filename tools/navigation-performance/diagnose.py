"""Closed-only controller. Its public channel accepts only locally constructed finite facts."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'sitemap-series')]
import campaign as c

BRANCH = 'diag/nav196-overlap-pair-once-20261202'
SUBJECT = 'measurement: bind nav196-overlap-pair-once-20261202'
PARENT = '5e7769f7cdf50cd190a552e5cfc82aee912645f7'
WORKFLOW = '.github/workflows/nav196-visible-closed-once.yml'
FLAGS = ('protocol','dispose','eof','broker','unit','root')

DETAILS = ('PROFILE','DOCUMENT_SURFACE','VISIBILITY','ANCESTOR_STYLE','RECT','CLIP_X','CLIP_Y','HIT',
           'TEXT_COLOR','RANGE','TEXT_COUNT','PLACEHOLDER','AREA_SIZE','PLACEHOLDER_CROP','GENERATED_PAINT',
           'IMAGE','OVERLAP','CROP_COUNT')

def scope(service):
    service.BRANCH, service.PARENT, service.SUBJECT = BRANCH, PARENT, SUBJECT
    service.HERE, service.DIR, service.WF = c.HERE, 'tools/sitemap-series/', WORKFLOW
    def admission():
        git = service.git
        event = Path(os.environ['GITHUB_EVENT_PATH'])
        c.checked(event.stat().st_size <= 4_000_000, 'ADMISSION')
        payload = json.loads(event.read_bytes())
        c.checked(payload['repository']['id'] == 1461221435 and os.environ.get('GITHUB_JOB') == 'staging'
                  and service.admitted(os.environ,payload,git('rev-parse','HEAD')), 'ADMISSION')
        c.checked(git('show','-s','--format=%P') == PARENT and git('show','-s','--format=%s') == SUBJECT
                  and not git('status','--porcelain','--untracked-files=all'), 'ADMISSION')
        pins_path = HERE/'diagnostic-pins.json'
        pins = json.loads(pins_path.read_bytes())
        changed = {line.split('\t')[1]:line.split('\t')[0].split()[0:2]
                   for line in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines()}
        prefix = 'tools/navigation-performance/'
        expected = {WORKFLOW, prefix+'diagnose.py', prefix+'diagnostic-expression.mjs', prefix+'tests/diagnostic.py'}
        c.checked(set(pins) == expected and set(changed) == expected|{prefix+pins_path.name}
                  and all(mode == [':100644','100644'] for mode in changed.values()), 'ADMISSION')
        prior = {}
        for path in ('tools/sitemap-series/pins.json',prefix+'pins.json',prefix+pins_path.name):
            prior.update(json.loads(git('show',PARENT+':'+path)))
        c.checked(all(c.digest(Path(name).read_bytes()) == digest for name,digest in (prior|pins).items()), 'ADMISSION')
    service.admission = admission

def bounded(value, maximum):
    return min(value,maximum+1) if type(value) is int and value>=0 else None

def validated_pair(pair):
    if type(pair) is not list or len(pair)!=9:
        return None
    roles=('HEADING','INPUT','RESULT','INPUT_WRAP','RESULT_WRAP','OTHER')
    tags=('H1','TEXTAREA','SPAN','DIV','ARTICLE','MAIN','ASIDE','LABEL','OTHER')
    edges=('START','END','FULL','INNER')
    for item,allowed in zip(pair[:7],(roles,tags,roles,tags,('DESC','SIB','BRANCH'),edges,edges)):
        if type(item) is not str or item not in allowed:
            return None
    if not all(type(v) is int and 1<=v<=limit for v,limit in zip(pair[7:],(1648,3292))):
        return None
    return pair.copy()

class Observation:
    scope = staticmethod(scope)
    def __init__(self):
        self.site = 'PRECONDITION'
        self.facts = {}
    def capture(self,row,controllers,doc):
        w = controllers[0] if len(controllers)==1 else None
        view = getattr(w,'presentation',None)
        view = view if type(view) is dict else {}
        reading = view.get('closedNav')
        reading = reading if type(reading) is dict else {}
        state = reading.get('state')
        phase = reading.get('phase')
        reads = bounded(row.get('reads'),2)
        denied = bounded(row.get('cdp_denied'),1)
        self.facts = dict(evaluations=bounded(getattr(w,'nav_evaluations',None),1),
            retirement=c.retirement_facts(row), reads=reads, twoReads=reads==2,
            cdpDenied=denied, zeroDenied=denied==0, moduleReady=view.get('closedModule') is True,
            readOK=state=='READ', documentMatch=reading.get('documentURL')==doc if state=='READ' else None,
            viewportClause=reading.get('detail') if state=='REJECT' and phase=='VIEWPORT' and reading.get('detail') in DETAILS else None,
            rejection=phase if state=='REJECT' and phase in ('DOCUMENT','VIEWPORT','HEADING') else None)
        if self.facts['viewportClause']=='OVERLAP':
            self.facts['overlap']=validated_pair(reading.get('pair'))
    def first(self):
        f = self.facts
        if self.site=='CONTROL' and f:
            for name,ok in [('EVALUATIONS',f['evaluations']==1),
                            *((key.upper(),f['retirement'][key]) for key in FLAGS),
                            ('READ_COUNT',f['twoReads']),('CDP_DENIED',f['zeroDenied']),('MODULE',f['moduleReady'])]:
                if not ok:return name
        if self.site=='READ' and f:
            return (f['rejection'] or 'READ_STATE') if not f['readOK'] else 'DOCUMENT_IDENTITY'
        return self.site

def main(args, observation):
    if args not in (['--closed'],['--visible']):return 1
    if args==['--closed']:
        import native_closed as native
        native.BRANCH,native.PARENT,native.SUBJECT,native.WORKFLOW=BRANCH,PARENT,SUBJECT,WORKFLOW
        scope(native.producer.service)
        return native.main()
    import physical
    sys.argv[1:]=['--fixture','visible']
    return physical.one('visible',observation)

if __name__=='__main__':
    # Child and inherited harness output are private. Only this descriptor can emit the summary.
    public=os.dup(1)
    with open(os.devnull,'wb') as sink:
        os.dup2(sink.fileno(),1);os.dup2(sink.fileno(),2)
    obs=Observation()
    try:
        code=main(sys.argv[1:],obs)
        first='PASS' if code==0 else 'PRECONDITION'
    except Exception as exc:
        code=1
        expected={'CONTROL':'PHYSICAL','READ':'PHYSICAL','PIXEL':'PHYSICAL_PAINT'}
        first=obs.first() if obs.site in expected and str(exc)==expected[obs.site] else 'PRECONDITION' if obs.site=='PRECONDITION' else 'STOP'
    line=json.dumps(dict(first=first,**obs.facts),separators=(',',':'),allow_nan=False).encode('ascii')
    os.write(public,(line if len(line)<=512 else b'{"first":"STOP"}')+b'\n')
    os.close(public)
    sys.exit(code)
