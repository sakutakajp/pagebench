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
PRIOR_182 = 'ea2e928f7c8ea52fef55adb69d9306dd7bc3e7eb'
PREVIOUS_TREE = '10fb925ba2334eeccb9f1566f31a199679f934c6'
AXES_TREE = '3edf87022bae94ae45371c8acec750085379e2dc'
NAV_TREE = 'd1736dc0627151a533b9e76986b12c6855906512'
DOCUMENT_TREE = 'd6552b275ee4583518cf39bbe53a585b2c7a605a'
HISTORY_TREE = '71db611e29a9f90cd5ad195d59e1c4ee2057c49e'
PAIR_TREE = '4064d55643deba7520dc9f0c122f7a364f54a24f'
PAINT_TREE = '41d43db38f03bb91a8c689a9f9dff15a670d3558'
CURRENT_TREE = 'a6238bc7a8a5dc76ef772b5968161adcb8a05293'
V3_FIRST = '6e3eaadb50dae84ac1c40167e2f19a402e5ee5d5'
V3_DICE = '912af2c763bf3282cd5b25f2fa466ddf39d9a06d'
V3_DISCOUNT = '927a03eef2f7b8f845f776b17954bcaf103d749b'
V3_PERCENTAGE = '7e3063ada60220b0890a1d02b309ab9e38a15175'
V3_SERIAL_37 = '9d8078cd8f9a701d0ab67f283fbb3c60339006b0'
V3_SERIAL_38 = 'ea7233262ec6140ac68cf1d37f413ec9383066a6'
V3_SERIAL_39 = 'a279c8845a1d1986852f38da3cebb30db87a4603'
V3_SERIAL_40 = '1e4e876b142111bb772323d11bb225f3adffb027'
ACTIVE_TREE = '143041f4c0b8cf3843bdc67d9bf9860e1b575676'
V3_BASE_TREE = 'c110a6f5c2f6442baad62345cae72e232b991ef5'
QUEUE_FINAL_TREE = '4b0fb00b9043e5cacdb0b36ab1e1f7d8beb4d3ea'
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
    git('apply', '--index', '-', data=(HERE / 'observed-ref.patch').read_bytes())
    require(git('write-tree') == PRIOR_182, 'PRIOR_182')
    git('apply','--index','-',data=(HERE/'input-paint.patch').read_bytes())
    require(git('write-tree') == 'e4d77ec36abbf15d88e0f21e2c863f1096b17f50','INPUT_PAINT_WITNESS')
    git('apply','--index','-',data=(HERE/'input-paint-ref.patch').read_bytes())
    require(git('write-tree') == PREVIOUS_TREE, 'PREVIOUS_WORKER')
    git('apply','--index','-',data=(HERE/'independent-axes.patch').read_bytes())
    require(git('write-tree') == AXES_TREE, 'AXES_BASE')
    git('apply','--index','-',data=(HERE/'navigation.patch').read_bytes())
    require(git('write-tree') == NAV_TREE, 'NAVIGATION_BASE')
    delta=(HERE/'document-commit.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest() == '72abd01922a04ea67df83093da66d677f4cc0e1e79cde0c6da97c445f7bc7d38','DOCUMENT_COMMIT_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==DOCUMENT_TREE,'DOCUMENT_TREE')
    git('apply','--index','-',data=(HERE/'history-ref.patch').read_bytes())
    require(git('write-tree')==HISTORY_TREE,'HISTORY_TREE')
    git('apply','--index','-',data=(HERE/'two-commits-ref.patch').read_bytes())
    require(git('write-tree')==PAIR_TREE,'PAIR_TREE')
    delta=(HERE/'paint-proof.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='32fdd0519fcf70279f66d8a94cca9f40f900452613266a9135d395d362a3117b','PAINT_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==PAINT_TREE,'PAINT_TREE')
    delta=(HERE/'current-paint.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='3e8bd71cb36dcd06bfaf9bc4512a966fda9983da9aeaff4f94b679f6211b88bc','CURRENT_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==CURRENT_TREE,'CURRENT_TREE')
    delta=(HERE/'queue-final.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='a39a54fdbcf1fd80193d9cb9492c8fe4343a83694b28db3ca1db11a6a2633829','QUEUE_FINAL_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==QUEUE_FINAL_TREE,'QUEUE_FINAL_TREE')
    delta=(HERE/'pilot-v3.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='9f1537e1ebfdb00ed4f42237d3ca2d1ae56b6e8d1feac77d2ecb3a31399cb97e','PILOT_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_BASE_TREE,'V3_BASE_TREE')
    delta=(HERE/'version-gate.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='058c5ef95dd149622a3f1bad3cbbf2269f892859706fc4eb3c5e3d60fb78f85c','VERSION_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_FIRST,'V3_FIRST')
    delta=(HERE/'dice-pilot.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='6765a7a376e3ecada551d986cb6a472829748528892116fded8431c67e8f7ee2','DICE_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_DICE,'V3_DICE')
    delta=(HERE/'body-pilot.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='14b3f6b4196ad0b7ba62a6639327de375c161de3ed00e4b878d645c634c99129','BODY_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_DISCOUNT,'V3_DISCOUNT')
    delta=(HERE/'percentage-pilot.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='ecb58c03953dec2ae2c6bc6e843d917d70b11d4d13f62ffe8967c0375bbb2914','PERCENTAGE_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_PERCENTAGE,'V3_PERCENTAGE')
    delta=(HERE/'radix-series.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='a397b86637046c114165199116e548b11fe1e5cf69bc05c9ca8bf6eea6a903c8','RADIX_PATCH')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_SERIAL_37,'V3_SERIAL_37')
    delta=(HERE/'radix-three.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='55d8af1e2f338f91fbef8baebe1b94e96ff3ccf03566e3ac10dadd803deee394','RADIX_THREE')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_SERIAL_38,'V3_SERIAL_38')
    delta=(HERE/'radix-171.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='ea2d0879be0ea6b8ce3d85a7a85e55c4058d1ff2417751a97b6a1087cd91af68','RADIX_171')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_SERIAL_39,'V3_SERIAL_39')
    delta=(HERE/'list-three.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='a8360e3b5ce0da88fe96442b8d27b857326d0dcee0da8568cbec29fd11d54205','LIST_THREE')
    git('apply','--index','-',data=delta)
    require(git('write-tree')==V3_SERIAL_40,'V3_SERIAL_40')
    delta=(HERE/'list-58-59-61.patch').read_bytes()
    require(hashlib.sha256(delta).hexdigest()=='d855b86fb0101adda21447bccebc603fb53ca7d80cd5d2642a253d4031b6616f','LIST_58_59_61')
    git('apply','--index','-',data=delta)
    source_check(True)


if __name__ == '__main__':
    if sys.argv[1:] == ['restore']:
        restore()
    elif sys.argv[1:] == ['activate']:
        activate()
    else:
        sys.exit(2)
