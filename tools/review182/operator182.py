"""One normal, create-only push. Never retry a submission with an existing receipt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from local182 import control_checkout, create
from policy import BASE, BRANCH_PREFIX, OLD, REPO, WORKFLOW, allocation, check_refs, official, reservation, require


class Cli:
    def __call__(self,path):
        result=subprocess.run(['gh','api','--hostname','github.com','--include','--method','GET',
            '-H','X-GitHub-Api-Version: 2026-03-10','repos/'+REPO+'/'+path],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=25)
        headers,sep,data=result.stdout.replace(b'\r\n',b'\n').partition(b'\n\n')
        first=headers.splitlines()[0].split() if headers else []
        status=int(first[1]) if len(first)>=2 and first[0].startswith(b'HTTP/') else 0
        if status==404 and path in ['git/ref/heads/'+n for n in OLD]:
            return None
        require(sep and result.returncode==0 and status==200
                and len(data)<=4_000_000,'API_RESPONSE')
        from policy import paged
        return paged(path,json.loads(data),b'rel="next"' in headers.lower())


def preflight(api,head,now):
    note=reservation(head)
    control_checkout(head)
    require(note['validFrom']<=now and now+32*60<note['until'] and api('git/ref/heads/main')['object']['sha']==BASE,'BASE_OR_EXPIRY')
    check_refs(api,note,published=False)
    allocation(api)
    prior=api('actions/runs?head_sha='+head+'&per_page=100')
    require(prior['total_count']==0 and prior['workflow_runs']==[],'HEAD_ALREADY_RUN')
    return note


def sync_directory(directory):
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)


def ready(directory,note,now):
    # Input from independent preflight. This program must never issue its own release or DB proof.
    from policy import canonical, check_ticket
    token=(directory/'serial-11-ticket.json').read_bytes()
    ticket=json.loads(token)
    require(canonical(ticket)==token,'TICKET_ENCODING')
    check_ticket(note,ticket,now)
    import hashlib
    expected=dict(ticket=hashlib.sha256(token).hexdigest(),reservation=note,verifiedDeployment=note['build'],verifiedSchema=note['schema'],
                  independentReader=True,priorVerified=[52,54,56,58,59,61,164,165,166,167,168,169,170,171],available=note['budgetBefore'])
    require((directory/'serial-11-ready.json').read_bytes()==canonical(expected),'PILOT_NOT_READY')


def send_once(api,head,directory,submit,clock=time.time):
    note=preflight(api,head,clock())
    require(directory.is_absolute() and directory.resolve()==directory and directory.is_dir(),'LEDGER')
    ready(directory,note,clock())
    create(directory/'pagebench-speed213-v3-s11-sent.json',note)
    sync_directory(directory)
    require(note==preflight(api,head,clock()),'CHANGED')
    ready(directory,note,clock())
    submit(note)
    create(directory/'push-confirmed.json',note)
    sync_directory(directory)


def push(note):
    import tempfile
    root=HERE.parents[1]
    def git(*args,**kwargs):
        return subprocess.check_output(['git','-C',str(root),*args],**kwargs)
    urls=git('remote','get-url','--all','--push','origin',text=True).splitlines()
    require(len(urls)==1 and urls[0] in ('https://github.com/'+REPO,'https://github.com/'+REPO+'.git'),'ORIGIN')
    # The advertised remote OID must be zero. receive-pack also compares this
    # advertised OID while holding the server-side ref lock.
    previous=Path(git('rev-parse','--path-format=absolute','--git-path','hooks/pre-push',text=True).strip())
    require(not os.access(previous,os.X_OK),'EXISTING_PUSH_HOOK')
    with tempfile.TemporaryDirectory() as tmp:
        hook=Path(tmp)/'pre-push'
        hook.write_text("#!/bin/sh\nset -eu\nread -r src sha dst old\n"+
            '[ "$sha" = "'+note['head']+'" ] && [ "$dst" = "'+note['ref']+'" ] && [ "$old" = "'+'0'*40+'" ] || exit 1\n'+
            'if read -r extra; then exit 1; fi\n')
        hook.chmod(0o700)
        git('-c','core.hooksPath='+tmp,'-c','push.followTags=false','-c','remote.origin.mirror=false',
            'push','--porcelain','origin',note['head']+':'+note['ref'],timeout=80)


def resolve(api,note,now):
    check_refs(api,note,published=True)
    lane=api(f'actions/workflows/{WORKFLOW}/runs?event=push&head_sha='+note['head']+'&per_page=100')
    rows=lane['workflow_runs']
    require(lane['total_count']==len(rows)==1,'RUN_UNKNOWN')
    run=rows[0]['id']
    row=official(api,run,note,now,finished=rows[0]['status']=='completed',allow_queued=True)
    allocation(api,run)
    return dict(run=run,attempt=row['run_attempt'],head=row['head_sha'],state=row['status'],conclusion=row.get('conclusion'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('preflight','send-once','resolve'))
    parser.add_argument('head')
    parser.add_argument('--ledger',type=Path)
    args=parser.parse_args()
    api=Cli()
    if args.mode=='preflight': print(json.dumps(preflight(api,args.head,time.time())))
    elif args.mode=='send-once': send_once(api,args.head,args.ledger,push)
    else:
        note=json.loads((args.ledger/'pagebench-speed213-v3-s11-sent.json').read_bytes())
        require(note==reservation(args.head),'RECEIPT')
        print(json.dumps(resolve(api,note,time.time())))
