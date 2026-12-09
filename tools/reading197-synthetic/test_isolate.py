import contextlib
import io
from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate


class Boundaries(unittest.TestCase):
    def test_network_and_root(self):
        args = isolate.command(Path('/isolated'))
        for prop in ['RootDirectory=/isolated', 'PrivateNetwork=yes', 'RestrictAddressFamilies=AF_UNIX',
                     'DynamicUser=yes', 'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'ProtectSystem=strict']:
            self.assertIn('--property='+prop, args)
        self.assertEqual(args[-2:], ['/app/node', '/app/tools/reading197-synthetic/start.mjs'])
        self.assertFalse(set(isolate.BIND) & {'/', '/run', '/home', '/tmp', '/etc'})

    def test_mount_targets_preexist_and_are_empty(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            isolate.prepare_mount_targets(root)
            for path in ('home', 'root', 'var/tmp', 'run/host', 'run/systemd/incoming'):
                target = root / path
                self.assertFalse(target.is_symlink())
                self.assertEqual(target.stat().st_uid, os.getuid())
                self.assertEqual(list(target.iterdir()), [])
            props = isolate.command(root)
            self.assertIn('--property=ProtectHome=yes', props)
            self.assertIn('--property=InaccessiblePaths=+/sys -+/run/systemd/incoming', props)

    def test_mount_target_collision_fails_before_launch(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'home').write_text('fixture')
            with self.assertRaises(FileExistsError):
                isolate.prepare_mount_targets(root)

    def test_exact_terminal(self):
        lines = [f'SYNTHETIC_{i} {n} {state}' for i,n in isolate.CASES for state in ('START','PASS')]
        full = '\n'.join(['SYNTHETIC NODE_ENTRY', *lines]).encode()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(isolate.report(full, 0), 0)
            self.assertEqual(isolate.report(full, 1), 1)
            self.assertEqual(isolate.report(full+b'\nextra', 0), 1)

    def test_log_boundary(self):
        for detail, visible in [('FRAME_UNCONFIRMED NAV_MISSING', True), ('unreviewed-content', False)]:
            lines = [f'SYNTHETIC_{i} {n} {state}' for i,n in isolate.CASES[:-1] for state in ('START','PASS')]
            lines.insert(0, 'SYNTHETIC NODE_ENTRY')
            lines += ['SYNTHETIC_197 visible START', 'SYNTHETIC_197 visible STOP '+detail]
            with contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(isolate.report('\n'.join(lines).encode(), 1), 1)
            self.assertEqual(detail in log.getvalue(), visible)

    def test_startup_and_exit_status(self):
        marker = b'SYNTHETIC NODE_ENTRY\n'
        for raw, status, expected in [
            (b'', 226, 'NO_NODE_ENTRY_STATUS_226_NAMESPACE'),
            (b'', 203, 'NO_NODE_ENTRY_STATUS_203_EXEC'),
            (b'private-data', 1, 'STARTUP_PROTOCOL'),
            (marker, 1, 'WORKER_INTERRUPTED'),
            (marker+b'SYNTHETIC STOP BOUNDARY\n', 1, 'STOP BOUNDARY'),
            (marker+b'SYNTHETIC STOP PROFILE\n', 1, 'STOP PROFILE'),
            (marker+b'SYNTHETIC STOP WORKER_INIT\n', 1, 'STOP WORKER_INIT'),
            (marker+b'SYNTHETIC STOP PROFILE\n', 0, 'ENVIRONMENT_OR_PROTOCOL'),
            (marker+b'SYNTHETIC STOP PROFILE private-data\n', 1, 'ENVIRONMENT_OR_PROTOCOL')
        ]:
            with self.subTest(expected=expected), contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(isolate.report(raw, status), 1)
                self.assertIn(expected, log.getvalue())
                self.assertNotIn('private-data', log.getvalue())

    def test_wrapper_child_and_cleanup(self):
        # Exercise the workflow entry function and actual child stdout/exit. Only
        # the private service and its root contents are replaced by this fixture.
        full = ['SYNTHETIC NODE_ENTRY'] + [
            f'SYNTHETIC_{i} {n} {s}' for i,n in isolate.CASES for s in ('START','PASS')]
        for lines, child_status, fail_cleanup, expected_status, expected_line in [
            (full, 0, False, 0, 'SYNTHETIC_197 visible PASS'),
            ([], 203, False, 1, 'SYNTHETIC STOP NO_NODE_ENTRY_STATUS_203_EXEC'),
            (['SYNTHETIC NODE_ENTRY','SYNTHETIC STOP PROFILE'], 1, True, 1, 'SYNTHETIC STOP PROFILE'),
            (full, 0, True, 1, 'SYNTHETIC_197 visible PASS'),
        ]:
            child = [sys.executable, '-I', '-c', 'import sys;sys.stdout.write('+repr('\n'.join(lines))+');sys.exit('+str(child_status)+')']
            with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, RUNNER_TEMP=d), \
                 patch.object(isolate, 'build'), patch.object(isolate, 'command', return_value=child), \
                 patch.object(isolate, 'restore_directories', side_effect=PermissionError() if fail_cleanup else None), \
                 contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(isolate.main(), expected_status)
                self.assertIn(expected_line, log.getvalue().splitlines())
                self.assertEqual('SYNTHETIC STOP ROOT_PERMISSION_CLEANUP' in log.getvalue(), fail_cleanup)
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_root_cleanup_leaves_foreign_empty_mount_point_for_parent_removal(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            mount = root / 'mount'
            mount.mkdir(mode=0o755)
            mount.chmod(0o755)
            real_stat = Path.stat
            def owner(path, **kwargs):
                st = real_stat(path, **kwargs)
                if path != mount:
                    return st
                return os.stat_result((*st[:4], st.st_uid+1, *st[5:]))
            with patch.object(Path, 'stat', owner):
                isolate.restore_directories(root)
            self.assertEqual(mount.stat().st_mode & 0o777, 0o755)


if __name__ == '__main__':
    unittest.main()
