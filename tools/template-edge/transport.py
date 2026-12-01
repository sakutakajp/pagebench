"""Fixed staging transport. The probe shares the real spawn and grant, with sealed input."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from measure import Broker
from authority import require

ENTRY = Path(__file__).with_name('broker.mjs')
def spawn(grant, stdin):
    require(grant and grant['job']=='staging','JIT')
    read_fd, write_fd = os.pipe()
    try:
        with os.fdopen(write_fd,'wb') as w:
            w.write(json.dumps(grant).encode())
        return subprocess.Popen([shutil.which('node'),str(ENTRY)],stdin=stdin,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,pass_fds=(read_fd,),cwd='/',
            env={'PATH':'/usr/bin:/bin','LANG':'C','PB_GRANT_FD':str(read_fd),
                 'PB_RUN':os.environ['GITHUB_RUN_ID'],'PB_HEAD':os.environ['GITHUB_SHA'],
                 'PB_JOB':os.environ['GITHUB_JOB']})
    finally:
        os.close(read_fd)

class LiveBroker(Broker):
    @classmethod
    def check_only(cls):
        return sealed_check(cls.grant)

    def __init__(self):
        self.child=spawn(self.grant,subprocess.PIPE)
        self.buf=bytearray()
        self.bound=False

def sealed_check(grant):
    # The last writer closes BEFORE exec. These two fixed commands cannot fetch.
    read_fd,write_fd=os.pipe()
    with os.fdopen(read_fd,'rb') as sealed:
        with os.fdopen(write_fd,'wb') as w:
            w.write(b'{"op":"bind","session":"check","frame":"check","loader":"check","witness":"OTHER_FETCH"}\n{"op":"close"}\n')
        child=spawn(grant,sealed)
    try:
        output=child.communicate(timeout=8)[0]
    except subprocess.TimeoutExpired:
        child.kill();child.wait()
        raise
    if child.returncode==1 and output==b'{"error":"OWNER"}\0':
        return 'OWNER'
    expected=[{'ready':True},{'closed':True,'ops':0,'bytes':0,'peak':0,'httpPeak':0,
                             'queued':0,'resumed':0,'queueWaitUs':0}]
    require(child.returncode==0 and len(output)<512 and output.endswith(b'\0')
            and [json.loads(v) for v in output[:-1].split(b'\0')]==expected,'BROKER_CLEANUP')
    return 'ZERO_OPERATIONS'
