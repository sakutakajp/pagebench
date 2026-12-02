"""Failure-only projection of the original first closed fixture receipts."""
import subprocess

EXIT_CLASSES = ('CLEAN', 'FAILURE', 'EXEC', 'CHROOT', 'GROUP', 'USER', 'NETWORK',
                'NAMESPACE', 'SECCOMP', 'OTHER', 'UNOBSERVED')
FLAGS = ('unit_collected', 'root_removed', 'clean_protocol', 'inside_boundary', 'page_bound')
# Fixed public package revisions for the Ubuntu 24.04 runner. Unknown revisions stay opaque.
VERSIONS = {s.encode(): s for s in ('255.4-1ubuntu8', *(
    f'255.4-1ubuntu8.{i}' for i in range(1, 33)))}


def installed_systemd():
    try:
        p = subprocess.run(('/usr/bin/dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', 'systemd'),
                           env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, cwd='/', close_fds=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return 'UNAVAILABLE'
    if p.returncode or not p.stdout.startswith(b'installed '):
        return 'UNAVAILABLE'
    return VERSIONS.get(p.stdout[len(b'installed '):], 'OTHER')


def project(row, role, checkpoint, binary, product):
    # A missing field can occur after an earlier short circuit; never turn it into a pass.
    tests = {}
    for key in FLAGS:
        if key not in row:
            tests[key] = None
        elif checkpoint == 'VALIDATE':
            tests[key] = row[key] is True
        else:
            tests[key] = bool(row[key])
    exit_class = row.get('unit_exit')
    tests['normalExit'] = None if 'unit_exit' not in row else exit_class == 'CLEAN'
    if checkpoint == 'COLLECT' and role == 'probe':
        tests['sandbox'] = bool(row['renderer_sandbox']) if 'renderer_sandbox' in row else None
        tests['zeroReads'] = not row['reads'] if 'reads' in row else None
    if checkpoint == 'VALIDATE':
        tests['binaryMatch'] = row['binary'] == binary if 'binary' in row else None
        tests['productMatch'] = row['chrome'] == product if 'chrome' in row else None
        shutdown = row.get('shutdown') or {}
        tests['eof'] = bool(shutdown['eof']) if 'eof' in shutdown else None
        paths = row.get('paths')
        tests['zeroPathCounts'] = not any(paths.values()) if type(paths) is dict else None
    return {'checks': tests, 'unitExit': exit_class if exit_class in EXIT_CLASSES else 'UNKNOWN'}


def diagnose(checkpoint, result, binary, product):
    # collect inserts each receipt before exercise; validate checks probe then measurement.
    roles = ('probe', 'measurement') if checkpoint == 'VALIDATE' else (
        'measurement' if 'measurement' in result else 'probe',)
    return {'checkpoint': checkpoint, 'systemdPackage': installed_systemd(),
            'receipts': {role: project(result.get(role, {}), role, checkpoint, binary, product)
                         for role in roles}}
