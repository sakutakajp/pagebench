"""Reconstruct the reviewed source tree in a disposable checkout. No Git network calls."""
import hashlib
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = '486e670cd799de8487b024dc08eae5886a9d06d2'
PAYLOAD = '1e3db9c98112dbbdd020dbeef95f2df0bea03cd3'
TREE = '13a1198f9fd8de274d9dacf8b1e37b2c5b98b3a0'
PRIOR_TREE = '2547aa0c636440ce9d85f18044c42d350b9464b5'
QUEUE_TREE = 'fe936cab319e92ba77ce4919dfba10b1db673b4c'
BASE_182 = '291aef6f12c6f8336fd7d51421157ea4906ed15c'
OBSERVED_TREE = '75fbe9470b4b761804c74969771a655a93f7ac91'
ACTIVE_TREE = '301e29962600761eb93309a215abcda5b7fc28c9'
PATCH = '91ba711bb2c4acdfbe5a22670cecbd3bbc303f3235a701dc3ec96624627d28c7'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(*argv, data=None):
    return subprocess.check_output(['git', *argv], input=data, stderr=subprocess.DEVNULL).decode().strip()


def source_check(active):
    require(git('rev-parse', 'HEAD') == PAYLOAD, 'PAYLOAD')
    require(git('write-tree') == (ACTIVE_TREE if active else TREE), 'SOURCE_TREE')
    require(not git('diff', '--name-only') and not git('ls-files', '--others', '--exclude-standard'), 'SOURCE_DIRTY')


def restore():
    require(git('rev-parse', 'HEAD') == BASE and not git('status', '--porcelain'), 'SOURCE_BASE')
    patch = (HERE.parent / 'review179' / 'payload.patch').read_bytes()
    require(hashlib.sha256(patch).hexdigest() == PATCH, 'PAYLOAD_PATCH')
    git('apply', '--index', '--whitespace=nowarn', '-', data=patch)
    require(git('write-tree') == TREE, 'PAYLOAD_TREE')
    oid = git('hash-object', '-w', '-t', 'commit', '--stdin', data=(HERE.parent / 'review179' / 'payload.commit').read_bytes())
    require(oid == PAYLOAD and git('show', '-s', '--format=%P', oid) == BASE, 'PAYLOAD_COMMIT')
    git('checkout', '--detach', oid)
    source_check(False)


def activate():
    source_check(False)
    git('apply', '--index', '-', data=(HERE.parent / 'review181' / 'worker.patch').read_bytes())
    require(git('write-tree') == PRIOR_TREE, 'PRIOR_WORKER')
    git('apply', '--index', '-', data=(HERE.parent / 'review181' / 'closed-queue.patch').read_bytes())
    require(git('write-tree') == QUEUE_TREE, 'CLOSED_QUEUE_TREE')
    git('apply', '--index', '-', data=(HERE.parent / 'review182' / 'regexp-182.patch').read_bytes())
    require(git('write-tree') == BASE_182, 'BASE_182')
    patch = (HERE.parent / 'closed-exit-once' / 'observations.patch').read_bytes()
    require(hashlib.sha256(patch).hexdigest() == 'bfebd0bd143165f854959cd0217fe2e5525a9eaa1c053bef862fce60d3eca0be', 'OBSERVATIONS_PATCH')
    git('apply', '--index', '-', data=patch)
    require(git('write-tree') == OBSERVED_TREE, 'OBSERVED_TREE')
    git('apply', '--index', '-', data=(HERE.parent / 'review182' / 'observed-ref.patch').read_bytes())
    require(git('write-tree') == 'ea2e928f7c8ea52fef55adb69d9306dd7bc3e7eb', 'BASE_OBSERVED_182')
    git('apply', '--index', '-', data=(HERE.parent / 'review198' / 'remaining-198.patch').read_bytes())
    require(git('write-tree') == '8709984856ab3c5472af8c4f56a06f8f0061875b', 'BASE_REMAINING_198')
    git('apply', '--index', '-', data=(HERE.parent / 'review198' / 'viewport-observation.patch').read_bytes())
    require(git('write-tree') == 'c720dc490ccc93afcc795854b8ca586afb2eb185', 'BASE_VIEWPORT_198')
    git('apply', '--index', '-', data=(HERE.parent / 'review198' / 'point-observation.patch').read_bytes())
    require(git('write-tree') == '5cf1c51d3e5b83960796527c7546d352b2db6a81','PRIOR_POINT_198')
    git('apply','--index','-',data=(HERE/'kana-202.patch').read_bytes())
    source_check(True)


if __name__ == '__main__':
    if sys.argv[1:] == ['restore']:
        restore()
    elif sys.argv[1:] == ['activate']:
        activate()
    else:
        sys.exit(2)
