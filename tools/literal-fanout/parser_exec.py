"""One local parse, bounded before Node starts. Stdin contains only delivered JS bytes."""
import ctypes
import os
from pathlib import Path
import resource
import signal
import sys

def main():
    parent = int(sys.argv[1])
    node = sys.argv[2]
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
        return 1
    for limit, maximum in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, 1536 * 1024**2),
                           (resource.RLIMIT_CPU, 2), (resource.RLIMIT_FSIZE, 0)):
        current = resource.getrlimit(limit)
        ceiling = min([maximum] + [n for n in current if n != resource.RLIM_INFINITY])
        resource.setrlimit(limit, (ceiling, ceiling))
    os.execv(node, [node, '--jitless', '--max-old-space-size=128',
                    str(Path(__file__).with_name('literal-index.mjs'))])

if __name__ == '__main__':
    sys.exit(main())
