import io
import json
import os
import stat
import struct
import sys
import tempfile
import unittest
import zipfile
from email.message import Message
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import distribution as dist


def make_archive(path, extra=()):
    elf = bytearray(64)
    elf[:6] = b"\x7fELF\x02\x01"
    elf[16:20] = b"\x03\0\x3e\0"
    files = [(n, mode, data) for n, mode, data in [
        ("chrome-linux64/chrome", 0o104755, elf),
        ("chrome-linux64/icudtl.dat", 0o100644, b"test"),
        ("chrome-linux64/resources.pak", 0o100644, b"test"),
        ("chrome-linux64/chrome_crashpad_handler", 0o100755, b"test")]] + list(extra)
    with zipfile.ZipFile(path, "w") as f:
        for name, mode, data in files:
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            f.writestr(info, data)


class Reply(io.BytesIO):
    def __init__(self, status, size):
        super().__init__(b"abc")
        self.status = status
        self.headers = Message()
        self.headers["Content-Length"] = size

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


class ArchiveTests(unittest.TestCase):
    def test_allowed_exact(self):
        for v in dist.VERSIONS:
            self.assertEqual(dist.target(v), "/chrome-for-testing-public/"+v+"/linux64/chrome-linux64.zip")
        for v in ["stable","158.0.8127.89","../../bad"]:
            with self.assertRaises(ValueError): dist.target(v)

    def test_transport_one_request_no_credentials_retry_redirect(self):
        for status, size, ok in [(200,"3",True),(200,"2",False),(200,"0",False),
                                 (302,"3",False),(403,"3",False),(429,"3",False),(200,"999999999",False)]:
            calls = []
            class Connection:
                def __init__(self, host, port, timeout, context):
                    self.verified = context.check_hostname and context.verify_mode == 2
                    calls.append((host, port, self.verified))
                def request(self, method, path, headers):
                    calls.append((method, path, headers))
                def getresponse(self): return Reply(status,size)
                def close(self): calls.append("CLOSE")
            with tempfile.TemporaryDirectory() as folder:
                def call(): return dist.download(dist.VERSIONS[0], Path(folder)/"archive",Connection)
                if ok: self.assertEqual(len(call()),64)
                else:
                    with self.assertRaises(ValueError): call()
                self.assertEqual(calls,[(dist.HOST,443,True),("GET",dist.target(dist.VERSIONS[0]),
                                                              {"Accept-Encoding":"identity"}),"CLOSE"])

    def test_archive_layout_crc_elf_and_privileges(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"archive"
            make_archive(path)
            out=Path(folder)/"private"
            self.assertEqual(len(dist.extract(path,out)),64)
            self.assertEqual((out/"chrome-linux64/chrome").stat().st_mode & 0o7777,0o500)
            b=bytearray(path.read_bytes());b[b.index(b"\x7fELF") + 47] ^= 1;path.write_bytes(b)
            with self.assertRaises(zipfile.BadZipFile): dist.extract(path,Path(folder)/"bad")

    def test_traversal_link_device_foreign_root_refused(self):
        for name,mode in [("chrome-linux64/../escape",0o100644),("/outside",0o100644),
                          ("chrome-linux64/x",stat.S_IFLNK|0o777),("chrome-linux64/fifo",stat.S_IFIFO),
                          ("chrome-linux64/dir\\escape",0o100644),("headless/chrome",0o100755)]:
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/"archive";make_archive(path,[(name,mode,b"forbidden")])
                with self.assertRaises(ValueError): dist.extract(path,Path(folder)/"out")
                self.assertFalse((Path(folder)/"escape").exists())

    def test_truncated_central_and_oversized_entry_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"archive";make_archive(path)
            data=bytearray(path.read_bytes());data[-14:-12]=struct.pack("<H",4097);path.write_bytes(data)
            with self.assertRaises(ValueError): dist.extract(path,Path(folder)/"bad")

if __name__ == "__main__": unittest.main()

