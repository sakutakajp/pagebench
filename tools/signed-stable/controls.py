"""No network or real installation. Adverse debs are inert local test packages."""
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import setup
import verify as v


class Signed(unittest.TestCase):
    def test_attested_release(self):
        self.assertEqual(v.verify_snapshot(v.ROOT)["debSha256"], v.DIGEST)

    def test_package_rejected_before_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad"
            p.write_bytes(b"xx")
            with patch.object(v,"SIZE",2), patch("subprocess.check_output") as invoke:
                with self.assertRaisesRegex(ValueError,"package SHA256"): v.inspect(p)
                invoke.assert_not_called()

    def test_archive_shape_and_version(self):
        import tarfile
        from contextlib import ExitStack
        for name, kind, content, wrong_version, reason in (
                ("chrome",tarfile.REGTYPE,b"x",True,"deb control"),
                ("../../x",tarfile.REGTYPE,b"",False,"package path"),
                ("chrome",tarfile.SYMTYPE,b"",False,"asset"),
                ("chrome",tarfile.LNKTYPE,b"",False,"asset"),
                ("resources.pak",tarfile.REGTYPE,b"PK\x03\x04",False,"nested asset"),
                ("unused",tarfile.REGTYPE,b"x",False,"required asset missing")):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
                p=Path(tmp)/"fixture"
                p.write_bytes(b"test")
                buf=io.BytesIO()
                with tarfile.open(fileobj=buf,mode="w") as tar:
                    m=tarfile.TarInfo("./opt/google/chrome/"+name)
                    m.size=len(content)
                    m.type=kind
                    tar.addfile(m,io.BytesIO(content))
                buf.seek(0)
                from unittest.mock import Mock
                proc=Mock(stdout=buf)
                proc.wait.return_value=0
                for k,value in (("SIZE",4),("DIGEST",hashlib.sha256(b"test").hexdigest())):
                    stack.enter_context(patch.object(v,k,value))
                stack.enter_context(patch("subprocess.check_output",side_effect=[b"google-chrome-stable\n",
                    (("old" if wrong_version else v.VERSION)+"\n").encode(),b"amd64\n"]))
                stack.enter_context(patch("subprocess.Popen",return_value=proc))
                with self.assertRaisesRegex(ValueError,reason): v.inspect(p)

    def test_fixed_transport(self):
        from email.message import Message
        from unittest.mock import Mock
        for status,size in ((302,v.SIZE),(403,v.SIZE),(200,v.SIZE+1),(200,v.SIZE)):
            response=io.BytesIO(b"")
            response.status=status
            response.headers=Message()
            response.headers['Content-Length']=str(size)
            conn=Mock()
            conn.getresponse.return_value=response
            with tempfile.TemporaryDirectory() as tmp, patch("http.client.HTTPSConnection", return_value=conn) as make:
                with self.assertRaises(ValueError): setup.fetch(Path(tmp)/"pkg")
                self.assertEqual(make.call_args.args,("dl.google.com",443))
                self.assertTrue(make.call_args.kwargs["context"].check_hostname)
                conn.request.assert_called_once_with("GET","/linux/chrome/deb/"+v.FILE,headers={"Accept-Encoding":"identity"})
                conn.close.assert_called_once()


if __name__=="__main__": unittest.main()
