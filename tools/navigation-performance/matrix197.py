"""Closed diagnostic entry. One fresh in-memory browser per case. No live grant or reading receipt."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'sitemap-series')]
import campaign as c
import release

PARENT = '8bb0a7691195f9aecbea97e6b7b7d9f9e47ccd28'
BRANCH = 'diag/reading197-matrix-closed-once-20261204'
SUBJECT = 'measurement: bind reading197-matrix-closed-once-20261204'
WORKFLOW = '.github/workflows/reading197-matrix-closed-once.yml'
PREFIX = 'tools/navigation-performance/'
PINS = PREFIX + 'matrix197-pins.json'
MODIFIED = {PREFIX + 'physical.py', PREFIX + 'ordinary_matrix.py'}
ADDED = {WORKFLOW, PREFIX + 'matrix197.py', PINS}
STAGES = {'ENTRY','ADMISSION','RECEIPT','NATIVE','UNIT','PROOF','NOTICE','PHYSICAL',
          'EVALUATION','RETIREMENT','TWO_READS','CDP_DENIED','MODULE','DOCUMENT','PACKET','AUDITOR'}
REASONS = {'ARGS','ADMISSION','CLOSED','CLEANUP','PROCESS_BARRIER','UNIT_CLEANUP',
           'RENDER_GLYPHS','RENDER_WITNESS','FRAME','BROKER_CLEANUP','PHYSICAL',
           'PHYSICAL_REJECT','TRACE_LIMIT','CLOSE_EVENT','LOCAL_COMPLETION','FINAL_COVERAGE'}


def scope(service):
    service.BRANCH, service.PARENT, service.SUBJECT = BRANCH, PARENT, SUBJECT
    service.HERE, service.DIR, service.WF = c.HERE, 'tools/sitemap-series/', WORKFLOW
    def admission():
        git = service.git
        event = Path(os.environ['GITHUB_EVENT_PATH'])
        c.checked(event.stat().st_size <= 4_000_000, 'ADMISSION')
        payload = json.loads(event.read_bytes())
        c.checked(payload['repository']['id'] == 1461221435 and os.environ.get('GITHUB_JOB') == 'staging'
                  and service.admitted(os.environ, payload, git('rev-parse', 'HEAD'))
                  and os.environ.get('GITHUB_WORKFLOW_REF') == f'sakutakajp/pagebench/{WORKFLOW}@refs/heads/{BRANCH}'
                  and os.environ.get('GITHUB_WORKFLOW_SHA') == os.environ['GITHUB_SHA'], 'ADMISSION')
        c.checked(git('show','-s','--format=%P') == PARENT and git('show','-s','--format=%s') == SUBJECT
                  and not git('status','--porcelain','--untracked-files=all'), 'ADMISSION')
        changed = {}
        for row in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines():
            meta, path = row.split('\t')
            before, after, _, _, status = meta.split()
            changed[path] = (before, after, status)
        expected = {p:(':100644','100644','M') for p in MODIFIED}
        expected.update({p:(':000000','100644','A') for p in ADDED})
        c.checked(changed == expected, 'ADMISSION')
        # Reconstruct the parent's effective pin set in its original override order.
        prior = {}
        for rev, path in [(release.PARENT,'tools/sitemap-series/pins.json'),(release.PARENT,PREFIX+'pins.json'),
                          (release.PARENT+'^^',PREFIX+'diagnostic-pins.json'),
                          (release.PARENT+'^',PREFIX+'diagnostic-pins.json'),
                          (release.PARENT,'tools/document-closed/pins.json'),(PARENT,PREFIX+'official197-pins.json')]:
            prior.update(json.loads(git('show',rev+':'+path)))
        pins = json.loads((HERE/'matrix197-pins.json').read_bytes())
        c.checked(set(pins) == (MODIFIED | ADDED) - {PINS}, 'ADMISSION')
        c.checked(all(c.digest(Path(path).read_bytes()) == digest for path,digest in (prior|pins).items()), 'ADMISSION')
    service.admission = admission


class Observation:
    stage = 'ENTRY'
    detail = None
    scope = staticmethod(scope)

    def mark(self, stage):
        c.checked(stage in STAGES, 'ARGS')
        self.stage = stage

    def verdict(self, code, output):
        # Both arguments are already captured by the unmodified acceptance check.
        options = {b'DOM_AND_LAST_FRAME_CHECKS_PASSED':'UNEXPECTED_PAINT_PASS', b'DOM_UNCONFIRMED':'DOM_UNCONFIRMED', b'FRAME_UNCONFIRMED':'FRAME_UNCONFIRMED',
                   b'LAST_FRAME_REJECTED':'LAST_FRAME_REJECTED'}
        known_errors = {b'DOCUMENT',b'NAV_CONTRAST',b'NAV_PAINT',b'FIELD_COVER',b'FIELD_GEOMETRY',b'FINAL_FRAME'}
        if code == 0:
            self.detail = options.get(output, 'UNKNOWN')
        else:
            self.detail = 'AUDITOR_EXIT' if code == 1 and output in known_errors else 'UNKNOWN'

    def failure(self, exc):
        if self.stage == 'AUDITOR' and exc.args == ('PHYSICAL_REJECT',) and self.detail:
            return self.detail
        if isinstance(exc, subprocess.TimeoutExpired):
            return 'TIMEOUT'
        arg = exc.args[0] if len(exc.args) == 1 else None
        return arg if type(arg) is str and arg in REASONS else 'UNKNOWN'


# Child stdout is a private protocol. Only exact failure tokens may cross the
# supervisor boundary; success requires the inherited output and exit status.
PASS = b'PHYSICAL_CONTROL_PASS\n'
DETAILS = REASONS | {'DOM_UNCONFIRMED','FRAME_UNCONFIRMED','LAST_FRAME_REJECTED',
                      'UNEXPECTED_PAINT_PASS','AUDITOR_EXIT','TIMEOUT','UNKNOWN','PHYSICAL_PAINT'}
FAILURES = {(s+' '+r+'\n').encode():s+' '+r for s in STAGES for r in DETAILS}
SCRIPT = str(HERE/'matrix197.py')
PARENT_CMD = ('/usr/bin/python3','-IB',SCRIPT,'--matrix')
ENV = ('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS',
       'GITHUB_REF','GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_JOB',
       'PB_HOSTED','RUNNER_OS','RUNNER_ARCH','GITHUB_WORKFLOW_REF','GITHUB_WORKFLOW_SHA')


def sequence():
    from physical import CASES
    from ordinary_matrix import cases
    return tuple((196, name) for name in CASES) + tuple((197, name) for name in cases(197))


def invoke(index, name):
    return subprocess.run(['/usr/bin/python3','-IB',SCRIPT,'--case',str(index),name],
                          env={k:os.environ[k] for k in ENV if k in os.environ}, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True, timeout=150)


def matrix(write):
    for index,name in sequence():
        prefix = f'CLOSED_{index} {name} '
        write(prefix+'START')
        try:
            result = invoke(index,name)
        except subprocess.TimeoutExpired:
            write(prefix+'STOP CHILD TIMEOUT')
            return 1
        except OSError:
            write(prefix+'STOP CHILD UNKNOWN')
            return 1
        if result.returncode != 0 or result.stdout != PASS:
            detail = FAILURES.get(result.stdout,'CHILD UNKNOWN') if result.returncode == 1 else 'CHILD UNKNOWN'
            write(prefix+'STOP '+detail)
            return 1
        write(prefix+'PASS')
    return 0


def run(args, obs, write):
    if args == ['--closed']:
        import native_closed as n
        n.BRANCH,n.PARENT,n.SUBJECT,n.WORKFLOW = BRANCH,PARENT,SUBJECT,WORKFLOW
        scope(n.producer.service)
        return n.main()
    if args == ['--matrix']:
        import native_closed as n
        from runner import trusted_dir
        from loading_check import basic
        scope(n.producer.service)
        n.producer.service.admission()
        g=n.producer.identity()
        c.checked(json.loads((trusted_dir(g['run'])/'closed.json').read_bytes()) == basic(g),'CLOSED')
        return matrix(write)
    c.checked(len(args)==3 and args[0]=='--case' and
              (args[1],args[2]) in {(str(i),n) for i,n in sequence()},'ARGS')
    # A direct invocation cannot skip to a later case or bypass serial stop.
    cmd=Path(f'/proc/{os.getppid()}/cmdline').read_bytes()
    c.checked(cmd==b'\0'.join(os.fsencode(w) for w in PARENT_CMD)+b'\0','ARGS')
    from physical import one
    index,name=int(args[1]),args[2]
    sys.argv[1:]=['--fixture',name] if index==196 else ['--ordinary-fixture','197',name]
    return one(name, ordinary=None if index==196 else index, observer=obs)


if __name__ == '__main__':
    args=sys.argv[1:]
    fd=os.dup(1)
    def emit(line):
        os.write(fd,(line+'\n').encode('ascii'))
    obs=Observation()
    child=args[:1]==['--case']
    # The supervisor captures the child's real stdout. All other non-protocol
    # output from library code is private, including native prerequisite output.
    with open(os.devnull,'wb') as sink:
        os.dup2(sink.fileno(),2)
        if not child:
            os.dup2(sink.fileno(),1)
    try:
        code=run(args,obs,emit)
        if args==['--closed']:
            emit('NATIVE PASS' if code==0 else 'NATIVE STOP')
    except Exception as exc:
        code=1
        detail=obs.failure(exc)
        emit(obs.stage+' '+detail if child else 'CONTROL STOP '+detail)
    finally:
        os.close(fd)
    sys.exit(code)
