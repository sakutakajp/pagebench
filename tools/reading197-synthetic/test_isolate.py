import contextlib
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate


class Boundaries(unittest.TestCase):
    def test_network_and_root(self):
        args = isolate.command(Path('/isolated'))
        for prop in ['RootDirectory=/isolated', 'PrivateNetwork=yes', 'RestrictAddressFamilies=AF_UNIX',
                     'DynamicUser=yes', 'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'ProtectSystem=strict']:
            self.assertIn('--property='+prop, args)
        self.assertEqual(args[-2:], ['/app/node', '/app/tools/reading197-synthetic/physical.mjs'])
        self.assertFalse(set(isolate.BIND) & {'/', '/run', '/home', '/tmp', '/etc'})

    def test_exact_terminal(self):
        lines = [f'SYNTHETIC_{i} {n} {state}' for i,n in isolate.CASES for state in ('START','PASS')]
        full = '\n'.join(lines).encode()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(isolate.report(full, 0), 0)
            self.assertEqual(isolate.report(full, 1), 1)
            self.assertEqual(isolate.report(full+b'\nextra', 0), 1)

    def test_log_boundary(self):
        for detail, visible in [('FRAME_UNCONFIRMED NAV_MISSING', True), ('unreviewed-content', False)]:
            lines = [f'SYNTHETIC_{i} {n} {state}' for i,n in isolate.CASES[:-1] for state in ('START','PASS')]
            lines += ['SYNTHETIC_197 visible START', 'SYNTHETIC_197 visible STOP '+detail]
            with contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(isolate.report('\n'.join(lines).encode(), 1), 1)
            self.assertEqual(detail in log.getvalue(), visible)


if __name__ == '__main__':
    unittest.main()
