"""One branch and one immutable tool. No storage destination or remote writer."""
import json
import os
from pathlib import Path
import campaign as c

HERE = Path(__file__).resolve().parent
BRANCH = 'diag/sitemap-nav-charcount-spacing-once-20261202'
SUBJECT = 'measurement: bind sitemap-nav-charcount-spacing-once-20261202'
PARENT = 'ec5c065d5f8223d152da4ba9a00bb16f24150feb'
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
        bound={c.WORKFLOW,*(prefix+name for name in ('fixture.mjs','fixture.test.mjs','jit.mjs',
                'jit.test.mjs','prior.json','release.py','tests/admission.py'))}
        if {name for name,h in pins.items() if h!=old_pins[name]}!=bound:
            raise service.Stop('ADMISSION')
        required={('M',k) for k in bound|{prefix+'pins.json'}}
        changed=set()
        for row in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines():
            meta,path=row.split('\t')
            before,after,_,_,status=meta.split()
            if (before,after,status)!=(':100644','100644','M'):
                raise service.Stop('ADMISSION')
            changed.add((status,path))
        if required!=changed:raise service.Stop('ADMISSION')
    service.admission=admission

def history():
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
    c.checked(len(spent)==len(stops)==3 and spent.isdisjoint(state['runs']) and
              all(row['attempt']==1 and row['visits']==row['scores']==row['artifacts']==0 for row in stops)
              and remaining-len(spent)==67 and len(seen)==130 and 196 not in seen,'HISTORY')
    c.checked(os.environ['GITHUB_RUN_ID'] not in spent,'RUN_REPLAY')
    return state
