"""Check the two admitted CDP views of each real fixture request, after closing its source."""
import json
from pathlib import Path
import shutil
import subprocess

from authority import require
from font import Measure
from runtime import Stop
from safe_headers import select_headers

class ProjectedMeasure(Measure):
    def __init__(self,*args):
        super().__init__(*args)
        self.views={}

    def half(self,p,sender,*,pause):
        super().half(p,sender,pause=pause)
        net=p['networkId' if pause else 'requestId']
        req=p['request']
        try:headers=select_headers(req['headers'],req['url'])
        except ValueError as exc:raise Stop(str(exc)) from None
        row=self.views.setdefault(net,{'url':req['url'],'method':req['method']})
        key='headers' if pause else 'startHeaders'
        require(key not in row and len(self.views)<=5 and req['url']==row['url'],'HEADER_COVERAGE')
        row[key]=headers
        if pause:row['type']=p['resourceType']
        else:row['networkType']=p.get('type')

    def collect(self):
        super().collect()
        require(set(self.views)==self.completed==set(self.matched) and len(self.views)==5,'HEADER_COVERAGE')
        result=subprocess.run([shutil.which('node'),str(Path(__file__).with_name('closed-proof.mjs'))],
            input=json.dumps(list(self.views.values())).encode(),capture_output=True,timeout=12,
            cwd='/',close_fds=True,env={'PATH':'/usr/bin:/bin','LANG':'C'})
        prefetch=[v for v in self.views.values() if v['url']=='http://127.0.0.1:47500/closed-prefetch.txt']
        require(len(prefetch)==1,'HEADER_COVERAGE')
        v=prefetch[0]
        safe_types={'Fetch','Prefetch','Other'}
        types=[v.get('networkType'),v.get('type')]
        marker=v['headers'].get('sec-purpose')=='prefetch'
        self.r['prefetchViews']={'network':types[0] if types[0] in safe_types else 'UNKNOWN',
                                 'fetch':types[1] if types[1] in safe_types else 'UNKNOWN','pauseMarked':marker}
        self.views.clear()
        safe={'HEADER_DUPLICATE','HEADER_PURPOSE','HEADER_SHAPE','HEADER_COVERAGE','HEADER_SYNTAX','HEADER_AUTHORITY','CREDENTIAL','REFERER','ORIGIN','UA'}
        if result.returncode:
            label=result.stdout.decode('ascii','ignore').strip()
            raise Stop(label if label in safe else 'HEADER_COVERAGE')
        require(result.stdout==b'{"pairs":5,"marked":1}\n','HEADER_COVERAGE')
        self.r['headerProjection']={'pairs':5,'marked':1}
