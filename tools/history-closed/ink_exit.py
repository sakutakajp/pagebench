"""Closed INK only. Sample the named unit; keep the service stderr on /dev/null."""
import json
import re
import subprocess
import threading
import time
from pathlib import Path

UNIT='pagebench-single-page-audit-once.service'
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C'}
FIELDS=('Id','RootDirectory','InvocationID','ActiveState','SubState','LoadState','Result','ExecMainCode','ExecMainStatus','Job')

def client_args(args):
    prefix=['/usr/bin/sudo','-n','--','/usr/bin/systemd-run','--system','--quiet','--pipe','--wait','--collect']
    if args[:len(prefix)]!=prefix or '--unit='+UNIT not in args or args[-2:]!=['/canary','--chrome']:
        raise ValueError('CLIENT_ARGS')
    # Only the launcher logs informational and error messages to the journal. Its FD 2
    # stays /dev/null and the Chrome execve environment is still the fixed environment.
    return [*args[:2],'SYSTEMD_LOG_TARGET=journal',*args[2:5],*args[6:]]

def query(root,invocation):
    p=subprocess.run(['/usr/bin/systemctl','--system','--no-pager','show','--all','--property='+','.join(FIELDS),UNIT],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=ENV,timeout=.7)
    if len(p.stdout)>2048:return 'UNAVAILABLE',None
    lines=p.stdout.decode('ascii').splitlines()
    if any('=' not in line for line in lines):return 'UNBOUND',None
    rows=dict(line.split('=',1) for line in lines)
    if len(rows)!=len(lines):return 'UNBOUND',None
    if rows.get('LoadState')=='not-found':return 'COLLECTED',None
    key=rows.get('InvocationID','')
    if (p.returncode or rows.keys()!=set(FIELDS) or rows['Id']!=UNIT or rows['RootDirectory']!=root or
        rows['LoadState']!='loaded' or not re.fullmatch('[a-f0-9]{32}',key) or key=='0'*32 or
        invocation is not None and key!=invocation):return 'UNBOUND',None
    if rows['ActiveState'] in ('inactive','failed') and rows['Job'] in ('','0'):
        if rows['ActiveState']=='inactive' and rows['SubState']=='dead' and rows['Result']=='success' and (
                rows['ExecMainCode'],rows['ExecMainStatus'])==('1','0'):return 'INACTIVE_SUCCESS_ZERO',key
        if rows['Result']=='timeout':return 'UNIT_TIMEOUT',key
        return 'FINAL_FAILURE',key
    if rows['Result']!='success':return 'MAIN_CONFLICT',key
    if rows['ExecMainCode']=='1' and rows['ExecMainStatus']=='0':return 'MAIN_ZERO',key
    if rows['ExecMainCode']!='0' or rows['ExecMainStatus']!='0':return 'MAIN_CONFLICT',key
    return 'BOUND',key

def client_pid(manager):
    expected=manager.args[manager.args.index('/usr/bin/systemd-run'):]
    # Inspect argv only for the exact launcher's descendants, never dump argv.
    tree=subprocess.check_output(['/usr/bin/ps','-e','-o','pid=,ppid=,comm='],env=ENV,timeout=2)
    if len(tree)>1024*1024:return None
    parents={};clients=[]
    for line in tree.splitlines():
        pid,ppid,name=line.split(None,2);parents[int(pid)]=int(ppid)
        if name==b'systemd-run':clients.append(int(pid))
    found=[]
    for pid in clients:
        parent=pid
        for _ in range(6):
            if parent==manager.pid:break
            parent=parents.get(parent,0)
        if parent!=manager.pid:continue
        if Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0')==[*(x.encode() for x in expected),b'']:
            found.append(pid)
    return found[0] if len(found)==1 else None

def client_labels(rows,pid,key):
    if not rows or len(rows)>=40:return 'CLIENT_UNOBSERVED'
    started=ended=False
    for r in rows:
        if (r.get('_PID')!=str(pid) or r.get('_UID')!='0' or r.get('_EXE')!='/usr/bin/systemd-run'
                or not isinstance(r.get('MESSAGE'),str) or r.get('PRIORITY') not in list('01234567')):
            return 'CLIENT_UNBOUND'
        message=r['MESSAGE']
        if message.startswith('Failed to query unit state:'):return 'CLIENT_UNIT_QUERY_ERROR'
        if int(r['PRIORITY'])<=4:return 'CLIENT_WARNING_OR_ERROR'
        if message.startswith('Running as unit:'):
            if started or message!='Running as unit: '+UNIT+'; invocation ID: '+key:
                return 'CLIENT_UNCONFIRMED'
            started=True
        if message.startswith('Main processes terminated with:') and message!='Main processes terminated with: code=exited/status=0':
            return 'CLIENT_MAIN_CONFLICT'
        if message.startswith('Finished with result:'):
            if not started or ended or message!='Finished with result: success':
                return 'CLIENT_UNCONFIRMED'
            ended=True
    return 'CLIENT_CLEAN' if started and ended else 'CLIENT_UNCONFIRMED'

class Watch:
    client_args=staticmethod(client_args)
    def __init__(self):
        self.t0=time.monotonic_ns();self.since=int(time.time())
        self.key=self.terminal_key=self.pid=self.thread=None
        self.stop=threading.Event()
        self.live='UNOBSERVED';self.main_zero=False;self.binding='UNOBSERVED'
        self.data=dict(waitStartMs=None,waitEndMs=None,waitStatus=None,waitTimedOut=False)
    def ms(self):return (time.monotonic_ns()-self.t0)//1000000
    def bind(self,p):
        prefix='--property=RootDirectory='
        roots=[arg[len(prefix):] for arg in p.args if arg.startswith(prefix)]
        if len(roots)!=1:raise ValueError('UNIT_ROOT')
        self.root=roots[0]
        if not re.fullmatch(r'/tmp/pb-private-root-[a-z0-9_]{8}/tree',self.root):raise ValueError('UNIT_ROOT')
        stage,self.key=query(self.root,None)
        if stage!='BOUND' or not self.key:raise ValueError('UNIT_BIND')
        self.pid=client_pid(p)
        self.binding='BOUND' if self.pid is not None else 'CLIENT_BIND'
    def bind_observer(self,p):
        try:self.bind(p)
        except Exception:self.binding='UNIT_UNOBSERVED'
    def sample(self):
        try:
            end=time.monotonic()+65
            while not self.stop.is_set() and time.monotonic()<end:
                state,key=query(self.root,self.key)
                if state=='MAIN_ZERO':self.main_zero=True
                if state in ('INACTIVE_SUCCESS_ZERO','UNIT_TIMEOUT','FINAL_FAILURE'):
                    self.terminal_key=key
                if state not in ('BOUND','MAIN_ZERO'):
                    self.live=state
                    return
                self.stop.wait(.008)
        except Exception:self.live='READ_ERROR'
    def start(self):
        if not self.key:return
        self.thread=threading.Thread(target=self.sample,daemon=True);self.thread.start()
    def end(self):
        self.stop.set()
        if self.thread:self.thread.join(1)
        label='CLIENT_UNOBSERVED'
        if self.pid:
            try:
                p=subprocess.run(['/usr/bin/journalctl','--system','--boot=0','--no-pager','--quiet','--output=json',
                    '--output-fields=_PID,_EXE,_UID,PRIORITY,MESSAGE','--lines=40','--since=@'+str(self.since),
                    '_PID='+str(self.pid),'_UID=0','_EXE=/usr/bin/systemd-run'],env=ENV,stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=2)
                if not p.returncode and len(p.stdout)<=65536:label=client_labels([json.loads(v) for v in p.stdout.splitlines()],self.pid,self.key)
            except Exception:pass
        terminal=self.manager_record()
        return dict(self.data,binding=self.binding,managerRecord=terminal,sameInvocation=self.key is not None and self.key==self.terminal_key,live=self.live,mainZero=self.main_zero or self.live=='INACTIVE_SUCCESS_ZERO',client=label)

    def manager_record(self):
        from queue_final import final_result
        return final_result(self.key.encode()) if self.key else 'UNBOUND'

def accepted_exit(f):
    return (f['binding']=='BOUND' and f['sameInvocation'] is True and f['live']=='INACTIVE_SUCCESS_ZERO' and
            f['client']=='CLIENT_CLEAN' and f['managerRecord']=='DEACTIVATED_SUCCESS' and
            type(f['waitStatus']) is int and f['waitStatus']==0 and not f['waitTimedOut'] and
            type(f['waitStartMs']) is int and type(f['waitEndMs']) is int and 0<=f['waitStartMs']<=f['waitEndMs'] and
            all(f[k] is True for k in ('ink','unitCollected','rootRemoved','closeAck','closeEof')))
