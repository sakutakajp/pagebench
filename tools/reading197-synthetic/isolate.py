"""Build a disposable, read-only service root and run only the fixed synthetic program."""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASES = [(196, name) for name in ('visible', 'inertCopy', 'blank', 'error', 'obscured', 'nonempty', 'unpainted')]
CASES.append((197, 'visible'))
REASONS = set(('BOUNDARY PROFILE BROWSER SANDBOX SCOPE DELIVERY NAVIGATION TRACE MODULE WORLD FRAME_BINDING '
               'VERDICT_MISMATCH LAST_FRAME_REJECTED DOM_UNCONFIRMED UNKNOWN EXPECTED_REJECTION PAINT').split())
REASONS.update({'CHROME_LAUNCH_UNCONFIRMED', 'CHROME_SPAWN', 'CHROME_EXIT_BEFORE_READY',
                'CDP_STARTUP_AFTER_SPAWN', 'CDP_VERSION', 'SANDBOX_PROOF', 'CDP_SETUP', 'CDP_CLOSE'})
REASONS.update('FRAME_UNCONFIRMED ' + code for code in (
    'TRACE_EVENTS NAV_MISSING NAV_COUNT NAV_TIME NAV_REPLACED VIEW_CROPS NO_SCREENSHOT SCREENSHOT_METADATA '
    'STREAM_ID STREAM_CHANGED FCP_WINDOW LATE_RENDER SNAPSHOT_MISSING SNAPSHOT_SIZE SNAPSHOT_ENCODING '
    'JPEG_DECODE IMAGE_GEOMETRY CROP_FORMAT CROP_BOUNDS CROP_PIXELS FIELD_GEOMETRY FINAL_FRAME UNKNOWN').split())
BIND = ('/usr/lib', '/usr/share/fonts', '/usr/share/fontconfig', '/etc/fonts', '/var/cache/fontconfig')


def prepare_mount_targets(root):
    # Prepare empty targets while the runner owns the tree, before sealing it.
    # The incoming mask has an empty target even without a manager-created mount point.
    for path in (*BIND, '/proc', '/dev', '/tmp', '/sys', '/usr/lib64',
                 '/home', '/root', '/var/tmp', '/run/host', '/run/systemd/incoming'):
        (root / path[1:]).mkdir(exist_ok=True, parents=True)


def build(root, assets, node):
    app = root / 'app'
    app.mkdir()
    # Copy only tracked tools, followed by the clean lockfile install. No checkout metadata.
    names = subprocess.check_output(['git', 'ls-files', '-z', 'tools'], cwd=REPO).split(b'\0')
    for name in filter(None, names):
        path = Path(os.fsdecode(name))
        dest = app / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = REPO / path
        if src.is_symlink() or not src.is_file():
            raise ValueError('SOURCE')
        shutil.copyfile(src, dest)
    deps = Path('tools/lighthouse-once/node_modules')
    shutil.copytree(REPO / deps, app / deps, symlinks=True)
    # npm's internal relative symlinks must remain within the dependency installation.
    for item in (app / deps).rglob('*'):
        if item.is_symlink() and not item.resolve(strict=True).is_relative_to(app / deps):
            raise ValueError('DEPENDENCY')
    shutil.copyfile(node, app / 'node')
    (app / 'node').chmod(0o555)
    (app / 'host-netns').write_text(os.readlink('/proc/self/ns/net'))
    protocol = ast.parse((REPO / 'tools/private-root-canary/protocol.py').read_text())
    proof, = [ast.literal_eval(s.value) for s in protocol.body if isinstance(s, ast.Assign)
              and isinstance(s.targets[0], ast.Name) and s.targets[0].id == 'SANDBOX']
    (app / 'sandbox-expression').write_text(proof)
    chrome = root / 'opt/google/chrome'
    chrome.mkdir(parents=True)
    fixed = json.loads((REPO / 'tools/signed-stable/runtime-assets.json').read_bytes())
    for name, record in fixed.items():
        if record is None:
            continue
        target = chrome / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(assets / name, target)
        with target.open('rb') as f:
            if target.stat().st_size != record['bytes'] or hashlib.file_digest(f, 'sha256').hexdigest() != record['sha256']:
                raise ValueError('BROWSER_PIN')
        target.chmod(0o555 if name in ('chrome', 'chrome_crashpad_handler') else 0o444)
    prepare_mount_targets(root)
    for lib in ('lib', 'lib64'):
        (root / lib).symlink_to('usr/' + lib)
    # The x86-64 system loader on Ubuntu is under /lib64, usually a symlink into /lib.
    loader = Path('/lib64/ld-linux-x86-64.so.2').resolve(strict=True)
    if not loader.is_relative_to('/usr/lib'):
        raise ValueError('LOADER')
    (root / 'usr/lib64/ld-linux-x86-64.so.2').symlink_to(loader)
    for path in [root, *root.rglob('*')]:
        if not path.is_symlink():
            path.chmod(0o555 if path.is_dir() or path.stat().st_mode & 0o111 else 0o444)


def command(root):
    properties = [
        'RootDirectory=' + str(root), 'DynamicUser=yes', 'NoNewPrivileges=yes', 'CapabilityBoundingSet=',
        'AmbientCapabilities=', 'PrivateNetwork=yes', 'RestrictAddressFamilies=AF_UNIX',
        'PrivateDevices=yes', 'PrivateIPC=yes', 'ProtectSystem=strict', 'ProtectHome=yes',
        'MountAPIVFS=yes', 'ProtectProc=invisible', 'ProcSubset=pid', 'ProtectControlGroups=yes',
        'InaccessiblePaths=+/sys -+/run/systemd/incoming', 'NotifyAccess=none', 'LimitCORE=0',
        'TemporaryFileSystem=/tmp:rw,nosuid,nodev,noexec,mode=1777', 'KillMode=control-group',
        'Delegate=no', 'UMask=0077', 'Restart=no', 'RuntimeMaxSec=360', 'TimeoutStopSec=10', 'TasksMax=384', 'MemoryMax=3G',
        'BindReadOnlyPaths=' + ' '.join(BIND),
    ]
    return ['/usr/bin/sudo', '-n', '/usr/bin/systemd-run', '--quiet', '--wait', '--pipe', '--collect', '--setenv=HOME=/tmp', '--setenv=LANG=C.UTF-8',
            *('--property=' + p for p in properties), '/app/node', '/app/tools/reading197-synthetic/start.mjs']


def report(raw, status):
    lines = raw.splitlines()
    if not lines:
        # systemd-run --wait returns service status when available. A number
        # alone does not prove which program originally issued that status.
        code = {203:'STATUS_203_EXEC', 210:'STATUS_210_CHROOT', 217:'STATUS_217_USER',
                225:'STATUS_225_NETWORK', 226:'STATUS_226_NAMESPACE',
                228:'STATUS_228_SECCOMP', 232:'STATUS_232_ADDRESS_FAMILIES',
                127:'STATUS_127'}.get(status, 'STATUS_OTHER')
        print('SYNTHETIC STOP NO_NODE_ENTRY_' + code)
        return 1
    if lines.pop(0) != b'SYNTHETIC NODE_ENTRY':
        print('SYNTHETIC STOP STARTUP_PROTOCOL')
        return 1
    print('SYNTHETIC NODE_ENTRY')
    if not lines:
        print('SYNTHETIC STOP WORKER_INTERRUPTED')
        return 1
    if status and len(lines) == 1:
        for reason in ('WORKER_INIT', 'BOUNDARY', 'PROFILE'):
            if lines[0] == ('SYNTHETIC STOP ' + reason).encode():
                print('SYNTHETIC STOP ' + reason)
                return 1
    position = 0
    for index, name in CASES:
        label = f'SYNTHETIC_{index} {name} '
        if lines[position:position+1] != [(label+'START').encode()]:
            break
        print(label+'START')
        position += 1
        if lines[position:position+1] == [(label+'PASS').encode()]:
            print(label+'PASS')
            position += 1
            continue
        if position+1 == len(lines) and status:
            for reason in REASONS:
                if lines[position] == (label+'STOP '+reason).encode():
                    print(label+'STOP '+reason)
                    return 1
        break
    if position == len(CASES)*2 == len(lines) and status == 0:
        return 0
    print('SYNTHETIC STOP ENVIRONMENT_OR_PROTOCOL')
    return 1


def restore_directories(root):
    for path in [root, *root.rglob('*')]:
        # Host systemd can create mount points owned by a different UID.
        # Their writable parent suffices to remove empty mount points.
        if not path.is_symlink() and path.is_dir() and path.stat().st_uid == os.getuid():
            path.chmod(0o700)


def main():
    status = 1
    stage = 'TEMP_PREPARE'
    try:
        temp = Path(os.environ['RUNNER_TEMP'])
        with tempfile.TemporaryDirectory(dir=temp) as directory:
            root = Path(directory) / 'root'
            root.mkdir()
            try:
                stage = 'ROOT_BUILD'
                build(root, temp / 'pb-signed-stable-107', Path(shutil.which('node')).resolve(strict=True))
                stage = 'UNIT_LAUNCH'
                result = subprocess.run(command(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, env={'PATH':'/usr/bin:/bin'}, timeout=400)
                stage = 'OUTPUT_PROTOCOL'
                status = report(result.stdout, result.returncode)
            except subprocess.TimeoutExpired as exc:
                if stage == 'UNIT_LAUNCH':
                    # Only emit the already allowlisted prefix; timeout always fails.
                    if exc.stdout:
                        report(exc.stdout, 1)
                    print('SYNTHETIC STOP UNIT_TIMEOUT')
                else:
                    print('SYNTHETIC STOP ' + stage)
            except Exception:
                print('SYNTHETIC STOP ' + stage)
            try:
                restore_directories(root)
            except OSError:
                print('SYNTHETIC STOP ROOT_PERMISSION_CLEANUP')
                status = 1
            stage = 'TEMP_CLEANUP'
    except Exception:
        print('SYNTHETIC STOP ' + stage)
        return 1
    return status


if __name__ == '__main__':
    raise SystemExit(main())
