"""Controlled Python producer checks with real pipes. exec/network are forbidden."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, main
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import isolate
import worker


class ProbeControls(TestCase):
    def drive(self, mode, status=None):
        # In-process writer placed at the same inherited FD as Node spawnSync.
        repo=Path(__file__).resolve().parents[2]
        read_fd,write_fd=os.pipe()
        read_copy=os.dup(read_fd)
        os.dup2(write_fd,3,inheritable=True)
        original_stat=Path.lstat
        def tool_stat(p):
            if p!=Path('/usr/bin/bwrap'):return original_stat(p)
            if mode=='missing':raise FileNotFoundError('fixture-secret')
            if mode=='stat':raise PermissionError('fixture-secret')
            return os.stat_result((status[0],0,0,1,status[1],0,1,0,0,0))
        def refuse_exec(path,argv,env):
            self.assertEqual(path,'/usr/bin/bwrap')
            self.assertEqual(env,{})
            self.assertFalse(os.get_inheritable(3))
            self.assertIn('/work/tools/font-isolation-closed/probe-bootstrap.mjs',argv)
            self.assertIn('--unshare-net',argv)
            raise PermissionError('fixture-secret')
        def forbidden(*args,**kwargs): self.fail('unexpected operation')
        try:
            with tempfile.TemporaryDirectory() as root,contextlib.chdir(repo),patch.object(sys,'argv',
                    ['worker','boundary','158.0.8127.36',root,sys.executable]),patch.object(Path,'lstat',tool_stat),patch.object(
                    os,'execve',side_effect=refuse_exec),patch.object(worker,'download',forbidden),patch('socket.socket',forbidden):
                with self.assertRaises((ValueError,OSError)):worker.main()
        finally:
            os.close(3)
            if write_fd!=3:os.close(write_fd)
            if read_fd!=3:os.close(read_fd)
        try:return os.read(read_copy,64)
        finally:os.close(read_copy)
    def test_missing(self):self.assertEqual(self.drive('missing'),b'AFM')
    def test_stat_error(self):self.assertEqual(self.drive('stat'),b'AFS')
    def test_file_owner(self):self.assertEqual(self.drive('owner',(0o100755,65534)),b'AFO')
    def test_setid(self):self.assertEqual(self.drive('mode',(0o104755,0)),b'AFP')
    def test_not_regular(self):self.assertEqual(self.drive('type',(0o120777,0)),b'AFT')
    def test_exec_error_and_pipe_closed_on_exec(self):self.assertEqual(self.drive('exec',(0o100755,0)),b'AFVHX')

if __name__=='__main__':main()
