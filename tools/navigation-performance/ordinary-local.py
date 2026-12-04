"""Offline test entry point. Run in an isolated checkout with the pinned node_modules installed."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

BASE = '58856302129dd98d562a7406350da32896299b80'
ROOT = Path(__file__).resolve().parents[2]
NAV = Path('tools/navigation-performance')
PROFILE = NAV / 'profile.mjs'
ROUTES = (197, 200, 198, 202, 203)

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def run():
    if BASE not in git('rev-list', '--parents', '-n1', 'HEAD').decode().split():
        raise ValueError('BASE')
    old = git('show', f'{BASE}:{PROFILE}').decode()
    line = 'export function checkPaint(trace,frame,loader,spec,view) {'
    end = "    if(hi-lo<18)throw Error('NAV_CONTRAST');\n  }\n}"
    if old.count(line) != 1 or old.count(end) != 1:
        raise ValueError('PROFILE_SHAPE')
    updated = old.replace(line, line.replace('spec,view)', 'spec,view,inspectFinal)'))
    updated = updated.replace(end, end[:-1] + '  if(inspectFinal)inspectFinal(image);\n}')
    opts = sys.argv[1:]
    if opts not in ([], ['--install-hook']):
        raise ValueError('ARGS')
    path = ROOT / PROFILE
    if opts and path.read_bytes() == old.encode():
        path.write_bytes(updated.encode())
    if path.read_bytes() != updated.encode():
        raise ValueError('HOOK')
    node = shutil.which('node')
    if not node:
        raise ValueError('NODE_BINARY')
    clean = {'PATH':os.defpath, 'LANG':'C', 'TZ':'UTC'}
    def checked(args, reason, data=None):
        result = subprocess.run([node,*args], cwd=ROOT, env=clean,
            input=data if data is not None else b'', stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode:
            raise ValueError(reason)
        return result.stdout
    # Reproduce the child seam with reduced environment and pinned local imports;
    # never forward stderr, trace data or browser output.
    for index in ROUTES:
        data = checked([str(NAV/'ordinary-closed.mjs'),'--expression',str(index)], 'EXPRESSION_IMPORT')
        if not 50 <= len(data) <= 64000:
            raise ValueError('EXPRESSION_SIZE')
        checked(['--check','--input-type=commonjs','-'],'EXPRESSION_SYNTAX', data)
    checked(['--test',str(NAV/'ordinary-test.mjs')],'JPEG_TEST')
    print('EXPRESSION_AND_JPEG_PASS')
if __name__ == '__main__':
    try:
        run()
    except ValueError as error:
        print(str(error) if str(error) in {'ARGS','BASE','PROFILE_SHAPE','HOOK','NODE_BINARY','EXPRESSION_IMPORT','EXPRESSION_SIZE','EXPRESSION_SYNTAX','JPEG_TEST'} else 'CONTROL_STOP')
        sys.exit(1)
    except Exception:
        print('CONTROL_STOP')
        sys.exit(1)
