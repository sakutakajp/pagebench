"""Parent-only correlation for the closed history cases. A missing final event cannot release this gate."""
import json
import re
import subprocess
import time
from pathlib import Path

from queue_final import ENV, FAILURE, SUCCESS, UNIT, RESULT

UNKNOWN = ('UNKNOWN', 'UNKNOWN')
SENDER = {'_PID': '1', '_UID': '0', '_COMM': 'systemd', '_TRANSPORT': 'journal', 'UNIT': UNIT}
FIELDS = ','.join((*SENDER, 'INVOCATION_ID', 'MESSAGE_ID', 'UNIT_RESULT'))


def now_us():
    return time.monotonic_ns() // 1000


def boot_id():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '')


def valid_id(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{32}', value) and value != '0' * 32


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def terminal(boot, key, begin, end):
    # A two-entry tail distinguishes a unique record from multiple candidates.
    # Filter by trusted manager identity; never request MESSAGE or worker output.
    args = ['/usr/bin/journalctl', '--system', '--boot=0', '--quiet', '--no-pager',
            '--lines=2', '--output=json', '--output-fields=' + FIELDS,
            *(k + '=' + v for k, v in SENDER.items()), 'INVOCATION_ID=' + key,
            'MESSAGE_ID=' + SUCCESS, 'MESSAGE_ID=' + FAILURE]
    proc = subprocess.run(args, cwd='/', env=ENV, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=1)
    if proc.returncode or len(proc.stdout) > 4096 or len(proc.stdout.splitlines()) != 1:
        raise ValueError
    row = json.loads(proc.stdout, object_pairs_hook=unique)
    if not isinstance(row, dict) or any(row.get(k) != v for k, v in SENDER.items()):
        raise ValueError
    if row.get('_BOOT_ID') != boot or row.get('INVOCATION_ID') != key:
        raise ValueError
    cursor = row.get('__CURSOR')
    stamp = row.get('__MONOTONIC_TIMESTAMP')
    if not isinstance(cursor, str) or not re.fullmatch('[!-~]{1,512}', cursor):
        raise ValueError
    if not isinstance(stamp, str) or not re.fullmatch('[0-9]{1,19}', stamp) or not begin <= int(stamp) <= end:
        raise ValueError
    if row.get('MESSAGE_ID') == SUCCESS and 'UNIT_RESULT' not in row:
        return cursor, int(stamp), 'NORMAL_TERMINAL'
    if row.get('MESSAGE_ID') == FAILURE and row.get('UNIT_RESULT') == 'timeout':
        return cursor, int(stamp), 'UNIT_TIMEOUT'
    if row.get('MESSAGE_ID') == FAILURE and row.get('UNIT_RESULT') in RESULT - {'success', 'timeout'}:
        return cursor, int(stamp), 'OTHER_TERMINAL', row['UNIT_RESULT']
    raise ValueError


class WaitTerminal:
    def __init__(self):
        self.child = self.watch = self.original_wait = self.original_observe = None
        self.window = None
        self.relative_us = None
        self.manager_result = 'UNKNOWN'
        self.other = None
        self.boot = self.begin = self.stop_us = None
        self.invalid = self.saw_timeout = self.saw_main_zero = False

    def attach(self, child, watch):
        # Called once just before the existing DISPOSE observer binds this Popen.
        try:
            if self.child is not None or watch is None:
                self.invalid = True
                return
            self.begin = now_us()
            self.boot = boot_id()
            if not valid_id(self.boot):
                return
            self.child, self.watch = child, watch
            self.original_wait, self.original_observe = child.wait, watch.observe
            child.wait = self.wait
            watch.observe = self.observe
        except (OSError, AttributeError, ValueError):
            self.invalid = True

    def wait(self, *args, **kwargs):
        start = now_us()
        if self.window is not None or args or kwargs != {'timeout': 65}:
            self.invalid = True
        # Pass the original result/exception to the existing lifecycle exactly once.
        try:
            rc = self.original_wait(*args, **kwargs)
        except (OSError, subprocess.TimeoutExpired):
            self.invalid = True
            raise
        self.window = start, now_us(), rc
        return rc

    def observe(self, rc, body):
        state = self.original_observe(rc, body)
        if state == 'LOADED':
            # NativeWait has just checked the exact unit, root and InvocationID.
            fields = dict(line.split(b'=', 1) for line in body.splitlines())
            result = fields[b'Result']
            main = fields[b'ExecMainCode'], fields[b'ExecMainStatus']
            if main == (b'1', b'0'):
                self.saw_main_zero = True
            elif main != (b'0', b'0') or self.saw_main_zero:
                self.invalid = True
            if fields[b'ActiveState'] == b'failed' and result == b'success':
                self.invalid = True
            if result == b'timeout':
                if self.other is not None:
                    self.invalid = True
                self.saw_timeout = True
            elif result != b'success':
                name = result.decode('ascii')
                if name not in RESULT or self.saw_timeout or self.other not in (None, name):
                    self.invalid = True
                self.other = name
            elif self.saw_timeout or self.other is not None:
                self.invalid = True
            if (self.stop_us is None and fields[b'ActiveState'] == b'deactivating'
                    and fields[b'SubState'] == b'stop-sigterm' and result == b'success'
                    and main == (b'1', b'0')):
                self.stop_us = now_us()
        elif state != 'COLLECTED':
            self.invalid = True
        return state

    def finish(self, row, facts):
        try:
            watch, child = self.watch, self.child
            if (self.invalid or child is None or self.window is None or watch.manager is not child
                    or watch.args is not child.args or not watch.thread or watch.thread.is_alive()
                    or not isinstance(watch.invocation, bytes) or boot_id() != self.boot
                    or not all(row.get(k) is True for k in ('unit_collected', 'root_removed'))
                    or not all(facts.get(k) is True for k in ('closeAck', 'closeEof'))):
                return UNKNOWN
            start, end, rc = self.window
            key = watch.invocation.decode('ascii')
            if (type(facts.get('waitStatus')) is not int or type(child.returncode) is not int or not valid_id(key) or type(rc) is not int or rc not in (0, 1)
                    or child.returncode != rc or facts.get('waitStatus') != rc
                    or facts.get('waitCode') != ('WAIT_ZERO' if rc == 0 else 'WAIT_NONZERO')
                    or row.get('unit_exit') != ('CLEAN' if rc == 0 else 'FAILURE')
                    or not self.begin <= start <= end <= now_us()):
                return UNKNOWN
            event = terminal(self.boot, key, self.begin, now_us())
            if event != terminal(self.boot, key, self.begin, now_us()):
                return UNKNOWN
            _, stamp, result = event[:3]
            if self.other is not None and (result != 'OTHER_TERMINAL' or self.other != event[3]):
                return UNKNOWN
            if result == 'OTHER_TERMINAL' and (self.saw_timeout or rc != 1):
                return UNKNOWN
            if result == 'NORMAL_TERMINAL' and self.saw_timeout:
                return UNKNOWN
            if result == 'UNIT_TIMEOUT' and rc != 1:
                return UNKNOWN
            if watch.read not in ('LOADED', 'COLLECTED', 'TIME_BOUND'):
                return UNKNOWN
            self.manager_result = result
            # A fast CLEAN wait can miss the main exit sample. Only the actual
            # duplicated PID 1 success record proves the final service result.
            # Never infer a missing main sample or waive a nonzero client.
            if not self.saw_main_zero and (result != 'NORMAL_TERMINAL' or rc != 0):
                return UNKNOWN
            if result == 'UNIT_TIMEOUT':
                # Result=timeout alone could also describe a startup/runtime timeout.
                if rc != 1 or self.stop_us is None or not self.begin <= self.stop_us < stamp:
                    return UNKNOWN
                result = 'STOP_TIMEOUT'
            elif self.saw_timeout:
                return UNKNOWN
            order = 'BEFORE_WAIT' if stamp < start else 'AFTER_WAIT' if stamp > end else 'IN_WAIT_WINDOW'
            self.relative_us = (start - self.begin, end - self.begin, stamp - self.begin)
            if result == 'NORMAL_TERMINAL' and rc != 0:
                return 'LAUNCHER_MISMATCH', order
            return result, order
        except (AttributeError, OSError, ValueError, subprocess.SubprocessError):
            return UNKNOWN
        finally:
            # The original service has returned and joined its observer in NativeExits.
            if self.child is not None and self.original_wait is not None:
                self.child.wait = self.original_wait
            if self.watch is not None and self.original_observe is not None:
                self.watch.observe = self.original_observe
