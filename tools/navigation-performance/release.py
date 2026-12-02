"""One branch and one immutable tool. No storage destination or remote writer."""
import json
import os
from pathlib import Path
import campaign as c

HERE = Path(__file__).resolve().parent
BRANCH = 'diag/sitemap-nav-charcount-overlap-pair-once-20261202'
SUBJECT = 'measurement: bind sitemap-nav-charcount-overlap-pair-once-20261202'
PARENT = '15458f3a2567a7e098275db6943433161ad1a97e'
SELECTION = (196,)
SERIES = 'STAGING_BROKERED_MOBILE_NAVIGATION_RENDER_ONLY_V1'
GATE = 'CLOSED_196_V1'

def scope(service):
    service.HERE=c.HERE
    service.DIR='tools/sitemap-series/'
    service.BRANCH,service.PARENT,service.SUBJECT,service.WF=BRANCH,PARENT,SUBJECT,c.WORKFLOW
    def admission():
        event=Path(os.environ['GITHUB_EVENT_PATH'])
        git=service.git
        if event.stat().st_size>4_000_000 or not service.admitted(os.environ,json.loads(event.read_bytes()),git('rev-parse','HEAD')):
            raise service.Stop('ADMISSION')
        if git('show','-s','--format=%P')!=PARENT or git('show','-s','--format=%s')!=SUBJECT or git('status','--porcelain','--untracked-files=all'):
            raise service.Stop('ADMISSION')
        prefix='tools/navigation-performance/'
        pins=json.loads((HERE/'pins.json').read_bytes())
        previous=json.loads(git('show',PARENT+':tools/sitemap-series/pins.json'))
        if c.WORKFLOW not in pins or any(k!=c.WORKFLOW and not k.startswith(prefix) for k in pins):
            raise service.Stop('ADMISSION')
        old_pins=json.loads(git('show',PARENT+':'+prefix+'pins.json'))
        if set(pins)!=set(old_pins):
            raise service.Stop('ADMISSION')
        for name,h in (previous|pins).items():
            if c.digest(Path(name).read_bytes())!=h:raise service.Stop('ADMISSION')
        bound={c.WORKFLOW,*(prefix+name for name in ('jit.mjs','jit.test.mjs','prior.json',
                'release.py','tests/admission.py','navigation_page.py','render_evidence.py','witness.mjs',
                'tests/render_replay.mjs','tests/test_render_evidence.py'))}
        if {name for name,h in pins.items() if h!=old_pins.get(name)}!=bound:
            raise service.Stop('ADMISSION')
        required={('M',k) for k in bound|{prefix+'pins.json'}}
        changed=set()
        for row in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines():
            meta,path=row.split('\t')
            before,after,_,_,status=meta.split()
            expected=(':100644','100644','M')
            if (before,after,status)!=expected:
                raise service.Stop('ADMISSION')
            changed.add((status,path))
        if required!=changed:raise service.Stop('ADMISSION')
    service.admission=admission

def selection(run_id):
    import resume
    state=resume.history()
    receipt=json.loads((HERE/'prior.json').read_bytes())
    run=receipt['run']
    c.checked(run not in state['runs'] and receipt['head']=='94364a91659ed7bf1ef10a83fe11381cb1732b5f' and receipt['selection']==[48,194] and
              receipt['states']==['STORED_READBACK']*2,'HISTORY')
    state=resume.observed_run(state,run,{k:receipt[k] for k in ('head','archive','kind','selection','states')})
    remaining, seen, _=resume.summary(state)
    # Pre-navigation runs spend one credit each without creating a page attempt.
    stops=receipt['preNavigation']
    spent={row['run'] for row in stops}
    c.checked(len(spent)==len(stops)==4 and spent.isdisjoint(state['runs']) and
              all(row['attempt']==1 and row['visits']==row['scores']==row['artifacts']==0 for row in stops)
              and remaining-len(spent)==66 and len(seen)==130 and 196 not in seen,'HISTORY')
    # This failure belongs to the navigation series. Keep its receipt separate from the standard-series rows.
    failed=receipt['navigationFailure']
    c.checked(failed['run']=='46951077478' and failed['job']=='143712176542' and failed['head']=='16b6c1771ac255b1dee84da0b0860b52eb269369'
              and failed['attempt']==1 and failed['index']==196 and failed['state']=='FAILED'
              and failed['first']=='RENDER_WITNESS' and failed['coverage']=='OBSERVED_ONLY'
              and failed['scores']==0 and failed['artifact']=='15644976628'
              and failed['archive']=='f1aadd294a8c8bff9ca2358d45fead097d5bde1d5c725a5046a6880caeae3487'
              and failed['run'] not in spent|state['runs'].keys(),'HISTORY')
    spent.add(failed['run'])
    c.checked(SELECTION==(failed['index'],) and remaining-len(spent)==65,'HISTORY')
    latest=receipt['overlapFailure']
    canonical=json.dumps(latest,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
    c.checked(c.digest(canonical)=='858dd5936a9b4ce30896ae5daf72e0fa7fab850dcf81486d49c93e130f1bcc49'
              and latest['head']==PARENT and SELECTION==(latest['index'],)
              and latest['run'] not in spent|state['runs'].keys(),'HISTORY')
    spent.add(latest['run'])
    c.checked(remaining-len(spent)==latest['remaining']==64,'HISTORY')
    c.checked(run_id not in spent,'RUN_REPLAY')
    return resume.select(state,SELECTION,run_id)
