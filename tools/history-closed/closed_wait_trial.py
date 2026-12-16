"""Closed-only diagnostic. No pilot, page, receipt, or artifact entry."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hosted


def run(args):
    hosted.require(args == ['--closed'], 'ARGS')
    hosted.run(wait_diagnostic=True)


if __name__ == '__main__':
    try:
        run(sys.argv[1:])
    except Exception as exc:
        code = str(exc)
        allowed = {'ARGS', 'HOST', 'PUSH', 'LOCAL_GRANT', 'CHILD_TOKEN', 'CONTROL_CHECKOUT',
                   'SANDBOX_PROBE', 'CLEANUP', 'CLASSIFICATION', 'TERMINAL_UNKNOWN'}
        print('HISTORY_WAIT_STOP', code if code in allowed else 'UNCONFIRMED', flush=True)
        sys.exit(1)
