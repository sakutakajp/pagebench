"""GitHub-hosted read-only admission and fixed single-page entry."""
import json
import os
from pathlib import Path
import re
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.append(str(HERE.parent / 'closed-exit-once'))
from policy import BINARY, GitHub, PATH, REPO, SERIES, allocation, check_refs, official, reservation, require
from local_closed import control_checkout, create, event, note_path
from source import source_check


def stage(api,env,mode,now):
    require(mode=='prepare'
            and env['GITHUB_WORKFLOW_SHA']==env['GITHUB_SHA'] and
            env['GITHUB_WORKFLOW_REF']==REPO+'/'+PATH+'@'+env['GITHUB_REF'],'WORKFLOW_CONTEXT')
    head,run=event(env)
    control_checkout(head)
    grant=reservation(head)
    check_refs(api,grant,published=True)
    allocation(api,run)
    row=official(api,run,grant,now)
    from policy import instant
    grant.update(run=run,until=min(grant['until'],instant(row['created_at'])+3600))
    create(note_path(env,run,mode),grant)


def main():
    mode,=sys.argv[1:]
    stage(GitHub(os.environ.pop('GITHUB_TOKEN')),os.environ,mode,time.time())
    print('PAGEBENCH_CLOSED_ADMITTED')


if __name__=='__main__':
    try: main()
    except Exception:
        print('PAGEBENCH_CLOSED_HOLD',file=sys.stderr)
        sys.exit(2)
