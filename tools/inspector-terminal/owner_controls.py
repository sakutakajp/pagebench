"""Actual exec/proc controls. The selected broker can read only sealed bind and close messages."""
from pathlib import Path
import json,os,subprocess,sys,tempfile,time

ROOT=Path(__file__).resolve().parents[2]
ENTRY='tools/inspector-terminal/launch.py'
OLD='tools/rum-closed/launch.py'
BRANCH='refs/heads/diag/inspector-terminal-staging-once-20261201'
def run(*args,**opts):
    return subprocess.run(list(args),cwd=ROOT,capture_output=True,timeout=15,**opts)
def git(*args):return run('git',*args,check=True).stdout.decode().strip()

def old_parent(env,base):
    # Read the identity of the actual historical script while it is in admission.
    # Do not modify it or run a forwarding child on its behalf.
    fifo=base/'empty-input';os.mkfifo(fifo,0o600)
    child=subprocess.Popen(['/usr/bin/python3','-I','-B',OLD,'--staging'],cwd=ROOT,
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        env={**env,'GITHUB_EVENT_PATH':str(fifo)})
    try:
        end=time.monotonic()+3
        expected=b'\0'.join(x.encode() for x in ['/usr/bin/python3','-I','-B',OLD,'--staging',''])
        while time.monotonic()<end and child.poll() is None:
            if Path(f'/proc/{child.pid}/cmdline').read_bytes()==expected:break
            time.sleep(.01)
        assert child.poll() is None and Path(f'/proc/{child.pid}/cmdline').read_bytes()==expected
        code="import {parentMatches} from './tools/inspector-terminal/owner.mjs';process.exit(parentMatches(Number(process.argv[1]))?1:0)"
        assert run('node','--input-type=module','-e',code,str(child.pid),env={'PATH':env['PATH']}).returncode==0
    finally:
        if child.poll() is None:child.terminate()
        child.wait(timeout=3)

def main():
    head=git('rev-parse','HEAD');scope=dict(run='123',head=head,attempt=1,job='staging',closed=True)
    subject=git('show','-s','--format=%s')
    event=dict(created=True,deleted=False,forced=False,ref=BRANCH,before='0'*40,after=head,
               head_commit=dict(id=head,message=subject),repository=dict(full_name='sakutakajp/pagebench'))
    cases={}
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);path=base/'event.json';path.write_text(json.dumps(event))
        env=dict(PATH=os.environ['PATH'],LANG='C',PB_HOSTED='github-hosted',GITHUB_SHA=head,GITHUB_REF=BRANCH,
                 GITHUB_REPOSITORY='sakutakajp/pagebench',GITHUB_EVENT_NAME='push',GITHUB_RUN_ATTEMPT='1',
                 GITHUB_ACTIONS='true',RUNNER_OS='Linux',RUNNER_ARCH='X64',GITHUB_EVENT_PATH=str(path),
                 GITHUB_RUN_ID='123',GITHUB_JOB='staging',PB_SEALED_OWNER_CHECK='1')
        old_parent(env,base)
        directory=base/'pagebench-staging-123';directory.mkdir(mode=0o700)
        c={**scope,'inlineControl':'CLOSED_DEFAULT_WORLD_BEACON_BYTES_RUM_FAILED','pairWitness':'OTHER_FETCH'}
        (directory/'closed.json').write_text(json.dumps(c))
        def invoke(name,opts,want,overrides=None):
            (directory/'jit.json').write_text(json.dumps({**c,'issued':int(time.time()*1000),**(overrides or {})}))
            child=run('/usr/bin/python3',*opts,env={**env,'RUNNER_TEMP':tmp})
            assert (child.returncode==0)==(want=='ZERO_OPERATIONS'),(name,child.returncode)
            assert json.loads(child.stdout)=={'sealedOwnerCheck':want},name
            assert all(not (directory/f).exists() for f in ('pagebench-cli-rum-source-v1.json','pagebench-cli-measurement-v2.json'))
            cases[name]=want
        args=['-I','-B',ENTRY,'--staging']
        invoke('exactParentRealBroker',args,'ZERO_OPERATIONS')
        invoke('consumed',args,'CONSUMED')
        (directory/'consumed').unlink()
        invoke('mismatchJob',args,'JIT',{'job':'other'})
        invoke('mismatchRun',args,'JIT',{'run':'124'})
        assert not (directory/'consumed').exists()
        for name,opts in [('swappedOptions',['-B','-I',ENTRY,'--staging']),
                          ('absoluteScript',['-I','-B',str(ROOT/ENTRY),'--staging']),
                          ('extraOption',['-I','-B','-q',ENTRY,'--staging'])]:
            invoke(name,opts,'OWNER');(directory/'consumed').unlink()
        # No grant and no commands to the actual forwarding entry.
        denied=run('node',str(ROOT/'tools/inspector-terminal/broker.mjs'),input=b'',env={'PATH':env['PATH']})
        assert denied.returncode==1 and denied.stdout==b'{"error":"OWNER"}\0'
    print(json.dumps(dict(passed=True,route='EXACT_EXEC_REAL_BROKER_SEALED_FIFO',cases=cases,
        previousRunningParentMatched=False,standalone='OWNER',authorizedOperations=0,
        expectedZeroReceipt=['ops','bytes','peak','httpPeak','queued','resumed','queueWaitUs'],native=False)))
if __name__=='__main__':main()
