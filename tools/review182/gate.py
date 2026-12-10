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


def history_proof(history,head,run):
    expected={"CONTROL":"UNCHANGED","REPLACE":"SAME_REPLACE","PUSH":"SAME_PUSH",
              "RELOAD":"NEW_SAME_URL","OTHER_URL":"NEW_OTHER_URL"}
    require(history.get("head")==head and history.get("run")==run and history.get("attempt")==1 and
            history.get("passed") is True and history.get("closed") is True and history.get("sandboxProbe") is True
            and history.get("retired")==5 and history.get("expected")==expected and
            set(history.get("cases",{}))==set(expected),"HISTORY_PROOF")
    for name,label in expected.items():
        row=history["cases"][name]
        same=name in ("CONTROL","REPLACE","PUSH")
        retirement=row.get("retirement",{})
        require(row.get("classification")==label and row.get("singleDocument") is same and
                row.get("secondDocumentRejected") is (not same) and retirement.get("unitExit")=="CLEAN" and
                retirement.get("unitCollected") is True and retirement.get("rootRemoved") is True,"HISTORY_PROOF")


def stage(api,env,mode,now):
    require(mode in ('prepare','admit')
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
    if mode=='admit':
        source_check(True)
        require(json.loads(note_path(env,run,'prepare').read_bytes())==grant,'RECHECK')
        d=Path(env['RUNNER_TEMP'])/f'pagebench-staging-{run}'
        proof=json.loads((d/'closed.json').read_bytes())
        require(proof==dict(run=str(run),head=head,attempt=1,job='staging',closed=True,profile=SERIES,
                            product='Chrome/158.0.8127.107',binary=BINARY,pairWitness='OTHER_FETCH',
                            inlineControl='CLOSED_JA_FONT_ROLES_AND_ENDPOINT'),'NATIVE_CLOSED')
        history=json.loads((Path(env['RUNNER_TEMP'])/'history-closed-summary.json').read_bytes())
        history_proof(history,head,run)
        issued=time.time()
        require(now<=issued<grant['until'],'ADMISSION_EXPIRED')
        create(d/'jit.json',dict(proof,issued=int(issued*1000)))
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
