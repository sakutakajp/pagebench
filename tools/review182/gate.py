"""GitHub-hosted read-only admission and fixed single-page entry."""
import json
import os
from pathlib import Path
import re
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from policy import BINARY, GitHub, PATH, REPO, SERIES, allocation, check_refs, official, reservation, require
from local182 import control_checkout, create, event, note_path
from source import source_check


sys.path.insert(0,str(HERE.parent/"history-closed"))
from acceptance import EXPECTED_GATE, accepted, current_accepted


def history_proof(history,head,run):
    expected=EXPECTED_GATE
    require(history.get("head")==head and history.get("run")==run and history.get("attempt")==1 and
            history.get("passed") is True and history.get("closed") is True and history.get("sandboxProbe") is True
            and current_accepted(history.get("current")) and history.get("retired")==5 and history.get("expected")==expected and
            set(history.get("cases",{}))==set(expected),"HISTORY_PROOF")
    require(all(accepted(name,history["cases"][name]) for name in expected),"HISTORY_PROOF")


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
    print('PAGEBENCH_182_ADMITTED')


if __name__=='__main__':
    try: main()
    except Exception:
        print('PAGEBENCH_182_HOLD',file=sys.stderr)
        sys.exit(2)
