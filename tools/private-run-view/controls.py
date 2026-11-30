"""Unprivileged controls for the candidate native check. Only synthetic local data."""
import io
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run

# Compile the exact production functions into a test child; no test switch in /canary.
PROBE = r'''
#define main production_main
#include "inside.c"
#undef main
int main(int argc,char **v) {
    if (argc!=3) return 2;
    if (!strcmp(v[1],"walk")) { walk_view(v[2],0); return 0; }
    if (!strcmp(v[1],"record")) return !mount_record(stdin,"/run/systemd/incoming",123,1);
    if (!strcmp(v[1],"actualmount")) {
        struct stat s;
        if(lstat(v[2],&s)) return 2;
        struct view_id id={s.st_dev,s.st_ino};
        return !attest_mount(v[2], &s,id,0);
    }
    return 2;
}
'''
GOOD = "123 2 0:20 /systemd/inaccessible/dir /run/systemd/incoming ro,nosuid - tmpfs tmpfs rw\n"


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.area = tempfile.TemporaryDirectory()
        temp = Path(cls.area.name)
        source = temp/"probe.c"
        source.write_text(PROBE)
        cls.exe = temp/"probe"
        subprocess.run(["/usr/bin/cc","-static","-Wall","-Wextra","-Werror","-O2",
                        "-I",str(HERE),source,"-o",cls.exe], check=True, env=run.ENV,capture_output=True)
        original=temp/"original.c"
        original.write_text('#define main original_main\n#include "inside.c"\n#undef main\n'
                            'int main(int argc,char **v){return argc==2 ? nftw(v[1],check_entry,8,FTW_PHYS) != 0 : 2;}\n')
        cls.old=temp/"old"
        subprocess.run(["/usr/bin/cc","-static","-Wall","-Wextra","-Werror","-O2","-I",
                        str(HERE.parent/"private-root-canary"),original,"-o",cls.old],
                       check=True,env=run.ENV,capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.area.cleanup()

    def probe(self, mode, path="/", data=""):
        return subprocess.run([self.exe,mode,path],input=data.encode(),capture_output=True,
                              timeout=5,env={})

    def test_mask_mount_records(self):
        self.assertEqual(self.probe("record", data=GOOD).returncode,0)
        bad = ["",GOOD*2,GOOD[:-1],GOOD.replace("123 ","124 "),GOOD.replace("ro,","rw,"),
               GOOD.replace(" - tmpfs "," - ext4 "),GOOD.replace("/systemd/inaccessible/dir ","/ "),
               GOOD+"124 123 0:21 / /run/systemd/incoming/sub ro,nodev - tmpfs tmpfs rw\n",
               "invalid\n"+GOOD]
        for x in bad:
            self.assertNotEqual(self.probe("record",data=x).returncode,0)

    def test_walk_plain_tree_and_absent_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/"fixture").mkdir()
            (p/"dangling").symlink_to(p/"missing")
            self.assertEqual(self.probe("walk",p).returncode,0)
            self.assertEqual(self.probe("walk",p/"missing").stdout,b"PB1 WALK_STAT\n")
            self.assertNotEqual(self.probe("actualmount",p).returncode,0)

    def test_socket_and_socket_link_fail(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as sock:
            p=Path(tmp)
            sock.bind(str(p/"peer"))
            (p/"alias").symlink_to(p/"peer")
            for name in ("peer","alias"):
                self.assertEqual(self.probe("walk",p/name).stdout,b"PB1 WALK_SOCKET\n")

    def test_unreadable_is_not_a_mask(self):
        self.assertNotEqual(os.geteuid(),0)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"fixture"
            p.mkdir(mode=0)
            try:
                self.assertTrue(os.access(p,os.F_OK))
                self.assertEqual(subprocess.run([self.old,p],env={},capture_output=True).returncode,1)
                self.assertEqual(self.probe("walk",p).stdout,b"PB1 WALK_UNREADABLE\n")
                self.assertNotEqual(self.probe("actualmount",p).returncode,0)
            finally:
                p.chmod(0o700)

    def test_link_failure_and_directory_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"cycle").symlink_to(p/"cycle")
            (p/"alias").symlink_to(p)
            for n in ("cycle","alias"):
                self.assertEqual(self.probe("walk",p/n).stdout,b"PB1 WALK_LINK\n")

    def test_live_kernel_readonly_mount(self):
        # Use this only when the local kernel offers the known read-only cgroup mount.
        target = Path("/sys/fs/cgroup")
        if not target.is_mount() or not (os.statvfs(target).f_flag & os.ST_RDONLY):
            self.skipTest("read-only cgroup mount unavailable")
        self.assertEqual(self.probe("actualmount",target).returncode,0)

    def test_scan_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            for _ in range(65):
                path/= "x"
                path.mkdir()
            self.assertEqual(self.probe("walk",tmp).stdout,b"PB1 WALK_LIMIT\n")

    def test_seed_and_service_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"tree"
            seed=run.seed_manager(root)
            directory=root.parent/"manager-seed"
            self.assertEqual(seed.st_uid,os.getuid())
            self.assertEqual(sorted(x.relative_to(directory).as_posix() for x in directory.rglob("*")),["incoming"])
            self.assertEqual(stat.S_IMODE(seed.st_mode),0o755)
            with self.assertRaises(FileExistsError):
                run.seed_manager(root)
            args=run.unit_args(root)
            self.assertIn("--property=BindReadOnlyPaths="+str(directory)+":/run/systemd:norbind",args)
            self.assertIn("--property=InaccessiblePaths=/sys -/dev/hugepages -/dev/mqueue /run/systemd/incoming",args)
            self.assertIn("--property=PrivateNetwork=yes",args)
            self.assertTrue(any("/run:mode=0755,nosuid,nodev" in a for a in args))
            self.assertEqual(args[-2:],["/canary","--chrome"])

    def test_entry_denies_without_exact_event(self):
        p=subprocess.run([sys.executable,"-I","-B",HERE/"run.py","--closed"],env={},
                         capture_output=True,timeout=9)
        r=json.loads(p.stdout)
        self.assertEqual((p.returncode,r["status"],r["inside_boundary"],r["live_enabled"],
                          r["score_adopted"]),(1,"ADMISSION",False,False,False))

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    print(json.dumps({"view_controls":result.testsRun,"failed":len(result.failures)+len(result.errors),
                      "optional_skipped":len(result.skipped),"passed":result.wasSuccessful()}))
    sys.exit(int(not result.wasSuccessful()))
