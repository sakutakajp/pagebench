"""Run unprivileged fixture and report controls; never launch a service."""
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run

# Test-only path routing. All named filesystem objects in host_view use tmp fixtures.
PROBE=r'''
#define _GNU_SOURCE
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <dirent.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <fcntl.h>
#include <unistd.h>
static const char *prefix;
static const char *mapped(const char *p) {
    static char buf[PATH_MAX];
    if(!prefix) return p;
    int n=snprintf(buf,sizeof buf,"%s%s",prefix,p);
    if(n<0 || (size_t)n>=sizeof buf) _exit(2);
    return buf;
}
static FILE *test_open(const char *p,const char *m) { return fopen(mapped(p),m); }
/* Positive tests model kernel mount metadata only in the probe. Tree enumeration,
 * missing files and endpoint socket metadata still use real temporary nodes. */
static int model;
static int virtual_id(const char *p) {
    return !strcmp(p,"/run/systemd") ? 11 : !strcmp(p,"/sys") ? 12 :
           !strcmp(p,"/run/systemd/incoming") ? 13 : 0;
}
static int test_lstat(const char *p,struct stat *s) {
    int r=lstat(mapped(p),s), id=virtual_id(p);
    if(!r && model && id) {
        s->st_dev=1; s->st_ino=id==11?3:2;
        s->st_mode=S_IFDIR|(id==11?0755:0);s->st_uid=s->st_gid=0;
    }
    return r;
}
static int test_flags(const char *p,struct statvfs *s) {
    int r=statvfs(mapped(p),s);
    if(!r && model && virtual_id(p)) s->f_flag|=ST_RDONLY;
    return r;
}
static int test_statx(int d,const char *p,int flags,unsigned int mask,struct statx *s) {
    int r=statx(d,mapped(p),flags,mask,s);
    if(!r && model && virtual_id(p)) {s->stx_mask|=STATX_MNT_ID;s->stx_mnt_id=virtual_id(p);}
    return r;
}
#define fopen test_open
#define lstat(p,s) test_lstat(p,s)
#define stat(p,s) stat(mapped(p),s)
#define statx(d,p,f,m,s) test_statx(d,p,f,m,s)
#define statvfs(p,s) test_flags(p,s)
#define opendir(p) opendir(mapped(p))
#define main service_main
#include "inside.c"
#undef main
int main(int argc,char **v) {
    if(argc!=3) return 2;
    if(!strcmp(v[1],"reject")) {struct findings r={0};r.field[0]=BIT(INODE);reject_view(&r);}
    if(!strcmp(v[1],"record")) printf("%u\n",mount_record(stdin,"/sys",123,1));
    else if(!strcmp(v[1],"walk")) printf("%u\n",walk_view(v[2],0));
    else if(!strcmp(v[1],"view") || !strcmp(v[1],"viewmodel")) {prefix=v[2];model=!strcmp(v[1],"viewmodel");host_view();}
    else return 2;
    return 0;
}
'''
GOOD=b"123 1 0:20 /systemd/inaccessible/dir /sys ro,nosuid - tmpfs tmpfs rw\n"

class Tests(unittest.TestCase):
    setup_stage="NOT_ENTERED"
    @classmethod
    def setUpClass(cls):
        cls.setup_stage="TEMP_DIR"
        cls.dir=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        t=Path(cls.dir.name)
        cls.setup_stage="PROBE_SOURCE"
        (t/'probe.c').write_text(PROBE)
        cls.exe=t/'probe'
        cls.setup_stage="PROBE_BUILD"
        try:
            run.compile_native(t/'probe.c',cls.exe,include=HERE)
        except run.Stop as e:
            cls.setup_stage=str(e) if str(e) in run.COMPILE_FAILURES else "PROBE_BUILD"
            raise
        cls.setup_stage="READY"

    def probe(self,mode,arg='/',data=b''):
        return subprocess.run([self.exe,mode,arg],input=data,capture_output=True,env={},timeout=5)

    def test_fortified_probe_and_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            source=p/'probe.c'
            source.write_text(PROBE)
            run.compile_native(source,p/'probe',include=HERE,fortified=True)
            run.compile_native(HERE/'inside.c',p/'helper',fortified=True)
            fail=subprocess.run([p/'probe','reject','/'],env={},capture_output=True)
            self.assertEqual(fail.returncode,1)
            r=run.receipt()
            with self.assertRaisesRegex(run.Stop,'^VIEW_REJECTED$'):
                run.record_view_failure(fail.stdout.rstrip(b'\n'),r)
            self.assertEqual(r['view_findings'],{'RUN_SEED':['INODE']})
            with open('/dev/full','wb',buffering=0) as full:
                failed_write=subprocess.run([p/'probe','reject','/'],stdout=full,
                                            stderr=subprocess.PIPE,env={},timeout=5)
            self.assertEqual((failed_write.returncode,failed_write.stderr),(2,b''))

    def test_compile_failure_projection(self):
        for raw,label in ((b'private [-Werror=unused-result]', 'CC_UNUSED_RESULT'),
                          (b'private [-Werror=other]', 'CC_OTHER_WARNING'),
                          (b'private unknown','CC_FAILED')):
            with patch.object(run.subprocess,'run',return_value=subprocess.CompletedProcess([],1,stderr=raw)):
                with self.assertRaises(run.Stop) as e:run.compile_native("source","out")
                self.assertEqual(str(e.exception),label)
        for exc,label in ((OSError('private'),'CC_START'),
                          (subprocess.TimeoutExpired(['private'],20),'CC_TIMEOUT')):
            with patch.object(run.subprocess,'run',side_effect=exc):
                with self.assertRaises(run.Stop) as e:run.compile_native("source","out")
                self.assertEqual(str(e.exception),label)

    def test_actual_unit_command(self):
        prop=[a for a in run.unit_args(Path('/tmp/test/tree')) if 'InaccessiblePaths=' in a]
        self.assertEqual(prop,['--property=InaccessiblePaths=+/sys -+/dev/hugepages -+/dev/mqueue +/run/systemd/incoming'])
        self.assertIn('--property=RootDirectory=/tmp/test/tree',run.unit_args(Path('/tmp/test/tree')))
        self.assertEqual((HERE/'inside.c').read_bytes(),(HERE.parent/'private-run-view/inside.c').read_bytes())

    def test_good_record_and_wrong_sources(self):
        self.assertEqual(self.probe('record',data=GOOD).stdout,b'0\n')
        bad=GOOD.replace(b'123 ',b'124 ').replace(b'ro,nosuid',b'rw,nosuid').replace(b'/systemd/inaccessible/dir',b'/').replace(b' - tmpfs ',b' - sysfs ')
        combined=bad*2+b'125 124 0:20 / /sys/test ro,nosuid - tmpfs tmpfs rw\n'
        bits=int(self.probe('record',data=combined).stdout)
        self.assertEqual({n for i,n in enumerate(run.MOUNT_REASONS) if bits & 1<<i},
                         {'WRONG_ID','OPTIONS','MASK_SOURCE','BACKING','STACKED','DESCENDANTS'})

    def test_broken_and_missing_record(self):
        for b,want in [(GOOD[:-1],'TABLE_INVALID'),(b'','NO_RECORD'),(b'invalid\n','TABLE_INVALID')]:
            self.assertTrue(int(self.probe('record',data=b).stdout) & 1<<run.MOUNT_REASONS.index(want))

    def test_same_walk_observes_independent_failures(self):
        with tempfile.TemporaryDirectory() as t,socket.socket(socket.AF_UNIX) as s:
            p=Path(t);s.bind(str(p/'sock'))
            (p/'cycle').symlink_to(p/'cycle')
            (p/'closed').mkdir(mode=0)
            try:
                bits=int(self.probe('walk',p).stdout)
                self.assertEqual(bits, (1<<1)|(1<<2)|(1<<3))
            finally:
                (p/'closed').chmod(0o700)

    def test_native_full_refusal_frame_and_parent(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            seed=p/'run/systemd'
            seed.mkdir(parents=True)
            (p/'sys').mkdir()
            (p/'run/credentials').symlink_to(p/'never-read')
            (p/'run/docker.sock').touch()
            (p/'proc/self').mkdir(parents=True)
            (p/'proc/self/mountinfo').write_bytes(GOOD)
            (p/'boundary').write_text('1 2 0 1 0 2')
            result=self.probe('view',p)
            self.assertEqual(result.returncode,1)
            self.assertNotIn(os.fsencode(t),result.stdout)
            self.assertNotIn(b'never-read',result.stdout)
            r=run.receipt()
            with self.assertRaisesRegex(run.Stop,'^VIEW_REJECTED$'):
                run.record_view_failure(result.stdout.rstrip(b'\n'),r)
            out=r['view_findings']
            self.assertIn('INODE',out['SYS'])
            self.assertIn('INODE',out['RUN_SEED'])
            self.assertEqual(out['INCOMING'],['NOT_INSPECTED'])
            self.assertEqual(out['CREDENTIALS'],['TYPE'])
            self.assertEqual(out['DOCKER'],['PRESENT'])
            self.assertTrue(all(out[x]==['NOT_INSPECTED'] for x in run.TREES))
            self.assertFalse(r['inside_boundary'] or r['score_adopted'])

    def test_complete_modeled_view_real_socket_negative(self):
        with tempfile.TemporaryDirectory() as t, socket.socket(socket.AF_UNIX) as peer:
            p=Path(t)
            for rel in ("run/systemd/incoming","sys","dev","work","tmp","var/tmp","proc/self"):
                (p/rel).mkdir(parents=True)
            (p/"boundary").write_text("1 2 1 2 1 3")
            (p/"proc/self/mountinfo").write_bytes(
                b"11 1 0:1 /seed /run/systemd ro,nodev - ext4 root rw\n"
                + GOOD.replace(b"123 ",b"12 ")
                + GOOD.replace(b"123 ",b"13 ").replace(b" /sys ",b" /run/systemd/incoming "))
            ok=self.probe("viewmodel",p)
            self.assertEqual((ok.returncode,ok.stdout),(0,b""))
            peer.bind(str(p/"tmp/fixed"))
            (p/"work/loop").symlink_to(p/"work/loop")
            bad=self.probe("viewmodel",p)
            self.assertEqual(bad.returncode,1)
            r=run.receipt()
            with self.assertRaisesRegex(run.Stop,'^VIEW_REJECTED$'):
                run.record_view_failure(bad.stdout.rstrip(b'\n'),r)
            self.assertEqual(r["view_findings"],{"TMP_TREE":["SOCKET"],"WORK_TREE":["LINK"]})

    def test_failure_frame_cannot_grant(self):
        good=b'PBV1'+b' 00000000'*20
        for f in (good,good[:-1],good+b' extra',good.replace(b'0',b'X',1),
                  b'PBV1'+b' 01000000'*20,b'PBV1 80000000'+b' 00000000'*19):
            r=run.receipt()
            with self.assertRaisesRegex(run.Stop,'^VIEW_FRAME$'):run.record_view_failure(f,r)
            self.assertEqual(r['view_findings'],{})
            self.assertFalse(r['inside_boundary'])

    def test_controller_failure_frame_prevents_grant(self):
        class Child:
            def __init__(self):
                self.stdin=io.BytesIO(); self.stdout=io.BytesIO()
            def wait(self,timeout): return 1
        child=Child()
        frame=b'PBV1 00000008'+b' 00000000'*19
        r=run.receipt()
        from contextlib import ExitStack,nullcontext
        with ExitStack() as stack:
            for k,v in [('host',None),('absent',True),('boundary_record','fixture'),
                        ('build','08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb'),
                        ('sentinels',nullcontext())]:
                stack.enter_context(patch.object(run,k,return_value=v))
            manager=stack.enter_context(patch.object(run,'manager_proof'))
            stack.enter_context(patch.object(run,'compile_native'))
            stack.enter_context(patch.object(run.subprocess,'Popen',return_value=child))
            wire=stack.enter_context(patch.object(run,'Wire')).return_value
            wire.frame.return_value=frame
            with self.assertRaisesRegex(run.Stop,'^VIEW_REJECTED$'):run.exercise(r)
            manager.assert_not_called();wire.exercise.assert_not_called()
            self.assertTrue(r['root_removed'] and r['unit_collected'])
            self.assertFalse(r['inside_boundary'])
            self.assertEqual(r['view_findings'],{'RUN_SEED':['INODE']})

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    res=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    passed=res.wasSuccessful() and Tests.setup_stage=='READY' and res.testsRun==10 and not res.skipped
    print(json.dumps({'root_relative_controls':res.testsRun,'setup_stage':Tests.setup_stage,'passed':passed}))
    sys.exit(int(not passed))
