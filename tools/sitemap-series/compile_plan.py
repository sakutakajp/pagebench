"""Compile two explicit inventories. Neither output grants network access."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, unquote
from manifest import ORIGIN, PRODUCTION, classification, digest, serialized

SITE_COMMIT='f58beefdfb868f1c7aa51dc36fb3085690707301'
SERIES='STAGING_BROKERED_MOBILE_SITEMAP_TEMPLATE_V1'
PER_SHARD=15
EXPECTED_MANIFEST='68952dc981110ac65ed4e1820d39fa8c5fa8ccd4a095467756f0c7bb15ba1ab9'

def catalogue(repo):
    rows=subprocess.check_output(['git','--git-dir='+str(repo),'ls-tree','-r',SITE_COMMIT,'--',
                                  'frontend/hirameki-dev/pages','frontend/hirameki-dev-ja-tools/pages'],text=True)
    templates=[]
    for row in rows.splitlines():
        meta,name=row.split('\t')
        if not name.endswith('.vue'):continue
        path=name.split('/pages/')[1][:-4].split('/')
        if path[-1]=='index':path.pop()
        parts=[];ranks=[]
        for p in path:
            if re.fullmatch(r'\[\.\.\.[A-Za-z0-9_]+\]',p):parts.append('.+');ranks.append(1)
            elif re.fullmatch(r'\[[A-Za-z0-9_]+\]',p):parts.append('[^/]+');ranks.append(2)
            elif '[' in p or ']' in p:break
            else:parts.append(re.escape(p));ranks.append(3)
        else:
            templates.append((re.compile('/'+'/'.join(parts)+('/' if parts else '')),tuple(ranks),name,meta.split()[2]))
    return templates

def compile_manifest(raw,templates,projection):
    if digest(raw)!=EXPECTED_MANIFEST:raise ValueError('MANIFEST_DRIFT')
    m=json.loads(raw)
    if serialized(m)!=raw:raise ValueError('MANIFEST_ENCODING')
    rows=[]
    for loc in sorted(m['eligible']+m['excluded_production']):
        kind,path=classification(loc)
        if kind not in ('STAGING','PRODUCTION_LOCATION') or (not re.fullmatch(r'/(?:(?:[a-z0-9_-]|%[0-9A-F]{2})+/)*',path) or quote(unquote(path),safe='/-_')!=path):raise ValueError('UNREVIEWED_ROUTE')
        if projection=='exact' and kind!='STAGING':status='EXCLUDED_ORIGIN';target=None
        elif projection=='proposed' or kind=='STAGING':
            status='PROPOSED_UNAPPROVED' if kind=='PRODUCTION_LOCATION' else 'PLANNED'
            target=ORIGIN+path
        else:raise ValueError('MODE')
        matches=[(rank,name,blob) for pat,rank,name,blob in templates if pat.fullmatch(path)]
        best=max((x[0] for x in matches),default=None)
        candidates=sorted([dict(path=name,blob=blob) for rank,name,blob in matches if rank==best])
        parts=path.strip('/').split('/')
        family=parts[1] if len(parts)>1 else ('locale-home' if parts[0] else 'root')
        rows.append(dict(index=len(rows),advertised=loc,target=target,status=status,locale=parts[0] or 'root',
                         family=family,sourceCandidates=candidates))
    return dict(manifest_sha256=EXPECTED_MANIFEST,site_source_commit=SITE_COMMIT,series=SERIES,projection=projection,
                records=rows,staging_origin=ORIGIN)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--site-repo',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();templates=catalogue(a.site_repo);raw=Path(__file__).with_name('manifest.json').read_bytes()
    a.output.mkdir(exist_ok=True)
    for mode in ('exact','proposed'):
        plan=compile_manifest(raw,templates,mode);data=serialized(plan)
        (a.output/(mode+'.json')).write_bytes(data)
        print(mode,digest(data),dict(Counter(r['status'] for r in plan['records'])),
              dict(Counter(len(r['sourceCandidates']) for r in plan['records'])))
if __name__=='__main__':main()
