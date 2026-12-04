"""Native controls only. Only the inherited parent can seal a receipt after all cases."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
import campaign as c
import release

HERE=Path(__file__).resolve().parent
SHELL=('shellIdle','shellOpaque','shellTransparentHit','shellPatternNoPointer','shellPseudo','shellPartial','shellClosedShadow')
def cases(index):
    if index==197:
        return ('visible','error','wrong','hidden','input','lateBlank','latePattern','footer',*SHELL)
    return ('visible','wrong')
def check_read(index,name,reading,page,observer=None):
    if observer is not None:
        c.checked(index == 197 and name in cases(197), "ARGS")
    c.checked(index == 197 and name in cases(197), 'PHYSICAL')
    if name in ('error', 'wrong', 'input'):
        c.checked(reading == {'state':'REJECT'}, 'PHYSICAL_REJECT')
        return
    c.checked(reading.get('state') == 'READ' and reading.get('documentURL') == c.target(index)['target']
              and isinstance(reading.get('pilot197'),dict), 'PHYSICAL')
    if observer is not None: observer.mark('PACKET')
    packet = {k:page.artifacts[k] for k in ('trace','frame','loader')}
    evidence = reading['pilot197']
    c.checked(evidence == {'state':'REJECT'} or
              (set(evidence) == {'state','view','field'} and evidence.get('state') == 'READ'), 'PHYSICAL')
    packet['reading'] = evidence
    raw = json.dumps(packet,allow_nan=False,separators=(',',':')).encode()
    c.checked(len(raw) <= 40*1024*1024, 'TRACE_LIMIT')
    if observer is not None: observer.mark('AUDITOR')
    result = subprocess.run([shutil.which('node'),str(HERE/'ordinary-closed.mjs'),'--reading197',str(index)],
        input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin','LANG':'C'},
        cwd='/',close_fds=True,timeout=50)
    if name in ('visible','footer'):
        allowed = (b'DOM_AND_LAST_FRAME_CHECKS_PASSED',)
    elif name in ('lateBlank','latePattern'):
        allowed = (b'DOM_UNCONFIRMED', b'LAST_FRAME_REJECTED')
    else:
        # All shell variants, including the idle wrapper, are inconclusive.
        allowed = (b'DOM_UNCONFIRMED',)
    if observer is not None:
        observer.verdict(result.returncode, result.stdout)
    c.checked(result.returncode == 0 and result.stdout in allowed, 'PHYSICAL_REJECT')

def run_matrix(g,base):
    from loading_check import basic
    c.checked(json.loads((base/'closed.json').read_bytes())==basic(g),'CLOSED')
    names=('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS',
           'GITHUB_REF','GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_JOB',
           'PB_HOSTED','RUNNER_OS','RUNNER_ARCH')
    for pos,index in enumerate(release.SELECTION):
        if pos:time.sleep(5)
        for name in cases(index):
            result=subprocess.run(['/usr/bin/python3','-I','-B',str(HERE/'entry.py'),'--ordinary-fixture',str(index),name],
                env={k:os.environ[k] for k in names if k in os.environ},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,close_fds=True,timeout=150)
            c.checked((result.returncode,result.stdout)==(0,b'PHYSICAL_CONTROL_PASS\n'),'CLOSED_'+str(index)+'_'+name)
