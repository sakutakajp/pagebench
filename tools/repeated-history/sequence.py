"""Revalidate each history notification against the one original document."""
from pathlib import Path
import shutil
import subprocess
import time

from authority import require
from event_evidence import project
from history_page import HistoryEvents, METHOD, fixture_receipt as previous_receipt
from local_measure import PercentFixture, PercentMemory
from method_evidence import MethodPage
from runtime import Stop


class RepeatedEvents(HistoryEvents):
    def event(self, method, params, sender):
        if method != METHOD:
            return super().event(method, params, sender)
        before = len(self.log)
        try:
            # Run the same underlying receiver as HistoryEvents.event. It bounds
            # and appends the original Page event, then enforces the session guard.
            # Only its single-notification decision is replaced here.
            return super(HistoryEvents, self).event(method, params, sender)
        except Stop as exc:
            if exc.args != ('FOREIGN_EVENT',):
                raise
            row = project(self, exc, method, params, sender)
            if isinstance(params, dict):
                facts = self.proof(params, sender, before)
                # 'first' remains a receipt fact. An earlier actual refusal
                # remains terminal even when this event has an identical URL.
                facts['noPriorFault'] = 'firstForeignEvent' not in self.tally and not self.tally['denials']
                facts['withinDeadline'] = time.monotonic() < self.deadline
                if (row['branch'] == 'OWNED_PAGE' and row['sender'] == row['frame'] == 'EXPECTED'
                        and facts['navigationType'] == 'historyApi' and facts['urlRelation'] == 'EXACT'
                        and all(v is True for k, v in facts.items() if k not in ('navigationType', 'urlRelation', 'first'))):
                    self.tally.setdefault('sameDocument', facts)
                    self.tally['sameDocumentCount'] = self.tally.get('sameDocumentCount', 0) + 1
                    return
                row['sameDocument'] = facts
            self.tally.setdefault('firstForeignEvent', row)
            raise

    def collect(self):
        super().collect()
        log = self.artifacts['log']
        require(log is self.log and sum(e['method'] == METHOD for e in log)
                == self.tally.get('sameDocumentCount', 0), 'LOCAL_COMPLETION')


class RepeatedPage(RepeatedEvents, MethodPage):
    pass


class RepeatedMemory(PercentMemory):
    def __init__(self):
        self.child = subprocess.Popen([shutil.which('node'), str(Path(__file__).with_name('fixture-source.mjs')),
            '--percent-fixture'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            close_fds=True, env={'PATH':'/usr/bin:/bin','LANG':'C'}, cwd='/')
        self.buf = bytearray()
        self.bound = False


class RepeatedFixture(RepeatedEvents, PercentFixture):
    broker_class = RepeatedMemory

    def collect(self):
        super().collect()  # complete the real V4 audit and reconcile the original log first
        require(self.tally.get('sameDocumentCount', 0) >= 2, 'LOCAL_FIXTURE')


def fixture_receipt(row, status):
    out = previous_receipt(row, status)
    tally = row.get('producer') or {}
    if 'sameDocumentCount' in tally:
        out['sameDocumentCount'] = tally['sameDocumentCount']
    return out
