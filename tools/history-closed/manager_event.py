"""Read-only, invocation-scoped subscription for the isolated INK experiment."""
import json
import os
import re
import select
import signal
import subprocess
import time
from pathlib import Path

UNIT = 'pagebench-single-page-audit-once.service'
SUCCESS = '7ad2d189f7e94e70a38c781354912448'
FAILURE = 'd9b373ed55a64feb8242e02dbe79a49c'
ENV = {'PATH':'/usr/bin:/bin','LC_ALL':'C'}
IO = dict(stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
          cwd='/', close_fds=True, env=ENV)
IDENTITY = {'_PID':'1', '_COMM':'systemd', '_UID':'0', '_TRANSPORT':'journal', 'UNIT':UNIT}
FIELDS = ','.join((*IDENTITY, 'INVOCATION_ID','MESSAGE_ID','UNIT_RESULT'))


def check(condition,code):
    if not condition:
        raise ValueError(code)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj)==len(pairs),'AMBIGUOUS')
    return obj


def bounded_line(stream, timeout):
    until = time.monotonic()+timeout
    data = bytearray()
    while len(data)<=4096:
        ready,_,_ = select.select([stream],[],[],max(0,until-time.monotonic()))
        check(ready,'MISSING')
        part = os.read(stream.fileno(),4097-len(data))
        check(part,'READER_EXIT')
        data.extend(part)
        if b'\n' in data:
            check(data.count(b'\n')==1 and data.endswith(b'\n') and len(data)<=4096,'AMBIGUOUS')
            return bytes(data)
        check(time.monotonic()<until,'MISSING')
    raise ValueError('SIZE')


class Subscription:
    def __init__(self,key):
        check(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key) and key!='0'*32,'UNBOUND')
        self.key = key
        self.boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')
        check(re.fullmatch('[a-f0-9]{32}',self.boot) and self.boot!='0'*32,'UNBOUND')
        self.begin_us = time.monotonic_ns()//1000
        self.reader = subprocess.Popen(self.command(['--follow','--no-tail']), **IO)

    def command(self, mode):
        return ['/usr/bin/journalctl','--system','--boot=0','--no-pager','--quiet','--output=json',
                '--output-fields='+FIELDS,*mode,*[k+'='+v for k,v in IDENTITY.items()],
                'INVOCATION_ID='+self.key, 'MESSAGE_ID='+SUCCESS, 'MESSAGE_ID='+FAILURE]

    def record(self,body):
        check(0<len(body)<=4096,'SIZE')
        row=json.loads(body,object_pairs_hook=unique)
        check(isinstance(row,dict) and all(row.get(k)==v for k,v in IDENTITY.items()) and
              row.get('_BOOT_ID')==self.boot and row.get('INVOCATION_ID')==self.key,'UNBOUND')
        stamp=row.get('__MONOTONIC_TIMESTAMP')
        cursor=row.get('__CURSOR')
        check(isinstance(stamp,str) and re.fullmatch('[0-9]{1,19}',stamp) and
              self.begin_us<=int(stamp)<=time.monotonic_ns()//1000,'STALE')
        check(isinstance(cursor,str) and re.fullmatch('[!-~]{1,512}',cursor),'CURSOR')
        if row.get('MESSAGE_ID')==FAILURE:
            return cursor,stamp,'MANAGER_FAILED'
        check(row.get('MESSAGE_ID')==SUCCESS and 'UNIT_RESULT' not in row,'CONFLICT')
        return cursor,stamp,'DEACTIVATED_SUCCESS'

    def finish(self):
        try:
            received=self.record(bounded_line(self.reader.stdout,2))
            check(self.reader.poll() is None,'READER_EXIT')
            replay=subprocess.run(self.command(['--lines=2']),timeout=2,**IO)
            check(replay.returncode==0 and len(replay.stdout)<=8192,'REPLAY_ERROR')
            lines=replay.stdout.splitlines()
            check(len(lines)==1,'REPLAY_COUNT')
            check(received==self.record(lines[0]),'REPLAY_MISMATCH')
            check(self.reader.poll() is None,'READER_EXIT')
            return received[2]
        finally:
            try:
                if self.reader.poll() is None:
                    self.reader.terminate()
                    try:code=self.reader.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        self.reader.kill()
                        self.reader.wait(timeout=1)
                        raise ValueError('READER_CLEANUP')
                    check(code in (0,-signal.SIGTERM,128+signal.SIGTERM),'READER_CLEANUP')
                else:
                    raise ValueError('READER_EXIT')
            finally:
                self.reader.stdout.close()
