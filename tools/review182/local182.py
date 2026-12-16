"""Offline checks at the existing native fixture, pilot, and per-page entry points."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from policy import BRANCH_PREFIX, OWNER, PATH, REPO, REPO_ID, canonical, positive, require
from policy import reservation, bind_worker


def create(path,obj):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(canonical(obj))
        f.flush()
        os.fsync(f.fileno())


def event(env):
    run=int(env['GITHUB_RUN_ID'])
    head=env['GITHUB_SHA']
    require(positive(run) and re.fullmatch('[a-f0-9]{40}',head) and env['GITHUB_REPOSITORY']==REPO
            and env['GITHUB_REF']=='refs/heads/'+BRANCH_PREFIX+head and env['GITHUB_EVENT_NAME']=='push'
            and env['GITHUB_RUN_ATTEMPT']=='1' and env['GITHUB_ACTIONS']=='true' and env['GITHUB_JOB']=='staging'
            and env['PB_HOSTED']=='github-hosted' and env['RUNNER_OS']=='Linux' and env['RUNNER_ARCH']=='X64','HOST')
    path=Path(env['GITHUB_EVENT_PATH'])
    require(path.stat().st_size<=131072,'EVENT_SIZE')
    e=json.loads(path.read_bytes())
    require(e['ref']==env['GITHUB_REF'] and e['repository']['id']==REPO_ID
            and e['repository']['full_name']==REPO and e['repository']['default_branch']=='main'
            and e['sender']['id']==OWNER and e['created'] is True and e['deleted'] is False
            and e['forced'] is False and e['before']=='0'*40 and e['after']==e['head_commit']['id']==head,'PUSH')
    return head,run


def note_path(env,run,stage):
    return Path(env['RUNNER_TEMP'])/f'pagebench-serial-review-{run}-{stage}.json'


def control_checkout(head):
    cmd=['git','-C',str(HERE.parents[1])]
    require(subprocess.check_output(cmd+['rev-parse','HEAD'],text=True).strip()==head and
            not subprocess.check_output(cmd+['status','--porcelain','--untracked-files=all']),'CONTROL_CHECKOUT')


def admit_child():
    env=os.environ
    require(not any(k in env for k in ('GITHUB_TOKEN','GH_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_PAT')),'CHILD_TOKEN')
    head,run=event(env)
    control_checkout(head)
    expected=reservation(head)
    bind_worker(expected)
    args=sys.argv[1:]
    require(args in (['--closed'],['--pilot'],['--page', '165'],['--page', '167'],['--page', '168']),'SINGLE_PAGE')
    stage='prepare' if args==['--closed'] else 'admit'
    record=json.loads(note_path(env,run,stage).read_bytes())
    deadline=record['until']
    require(type(deadline) in (int,float) and expected['validFrom']<=time.time()<deadline<=expected['until'] and
            canonical(record)==canonical(dict(expected,run=run,until=deadline)),'LOCAL_GRANT')
    return expected
