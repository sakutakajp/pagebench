"""One branch and one immutable tool. No storage destination or remote writer."""
import json
import os
from pathlib import Path
import campaign as c

HERE = Path(__file__).resolve().parent
BRANCH = 'diag/sitemap-reading197-once-20261204'
SUBJECT = 'measurement: bind sitemap-reading197-once-20261204'
PARENT = '58856302129dd98d562a7406350da32896299b80'
SELECTION = (197,)
SERIES = 'PAGEBENCH_NAVIGATION_READING_V1'
GATE = 'CLOSED_READING197_V1'

def scope(service):
    service.HERE=c.HERE
    service.DIR='tools/sitemap-series/'
    service.BRANCH,service.PARENT,service.SUBJECT,service.WF=BRANCH,PARENT,SUBJECT,c.WORKFLOW
    def admission():
        event=Path(os.environ['GITHUB_EVENT_PATH'])
        git=service.git
        if event.stat().st_size>4_000_000 or not service.admitted(os.environ,json.loads(event.read_bytes()),git('rev-parse','HEAD')):
            raise service.Stop('ADMISSION')
        if os.environ.get('GITHUB_JOB')!='staging' or json.loads(event.read_bytes()).get('repository',{}).get('id')!=1461221435:
            raise service.Stop('ADMISSION')
        if git('show','-s','--format=%P')!=PARENT or git('show','-s','--format=%s')!=SUBJECT or git('status','--porcelain','--untracked-files=all'):
            raise service.Stop('ADMISSION')
        prefix='tools/navigation-performance/'
        prior={}
        for rev,filename in ((PARENT,'tools/sitemap-series/pins.json'),(PARENT,prefix+'pins.json'),
                             (PARENT+'^^',prefix+'diagnostic-pins.json'),(PARENT+'^',prefix+'diagnostic-pins.json'),
                             (PARENT,'tools/document-closed/pins.json')):
            prior.update(json.loads(git('show',rev+':'+filename)))
        pins=json.loads((HERE/'official197-pins.json').read_bytes())
        files={prefix+'official197-pins.json'}
        for name,digest in pins.items():
            if (not name.startswith(prefix) and name!=c.WORKFLOW) or '..' in name or c.digest(Path(name).read_bytes())!=digest:
                raise service.Stop('ADMISSION')
            files.add(name)
        for name,digest in (prior|pins).items():
            if c.digest(Path(name).read_bytes())!=digest:raise service.Stop('ADMISSION')
        changed=set()
        for row in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines():
            meta,path=row.split('\t')
            before,after,_,_,status=meta.split()
            if (before,after,status) not in ((':100644','100644','M'),(':000000','100644','A')):
                raise service.Stop('ADMISSION')
            changed.add(path)
        if files!=changed:raise service.Stop('ADMISSION')
    service.admission=admission
