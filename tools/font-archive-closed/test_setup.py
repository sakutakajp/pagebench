"""Offline controls. Temporary files are owned by the unprivileged test user."""
import hashlib
import io
import lzma
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_setup as m
import place

RELEASE = 'Origin: Ubuntu\nLabel: Ubuntu\nSuite: noble-security\nCodename: noble\nArchitectures: amd64\nComponents: main\nDate: Mon, 30 Nov 2026 00:00:00 UTC\n'
T = m.date_value(m.field(RELEASE, 'Date'))


class Archive(unittest.TestCase):
    def test_freshness_without_explicit_expiry(self):
        self.assertEqual(m.release_window(RELEASE,T,0,T+1),T+m.MAX_AGE)
        for now in (T-1,T+m.MAX_AGE):
            with self.assertRaises(ValueError): m.release_window(RELEASE,T,0,now)

    def test_signed_expiries_and_ambiguous_origin(self):
        for r,exp in [(RELEASE, T+1),(RELEASE+'Valid-Until: Mon, 30 Nov 2026 00:00:01 UTC\n',0),
                      (RELEASE+'Origin: Ubuntu\n',0),(RELEASE.replace('noble-security','noble-proposed'),0)]:
            with self.assertRaises(ValueError): m.release_window(r,T,exp,T+2)

    def test_fixed_get_only(self):
        with patch.object(m,'build_opener',side_effect=AssertionError):
            for k in ['https://example.invalid/','../InRelease',m.POCKET+'main/binary-amd64/Packages.xz']:
                with self.assertRaises(ValueError): m.get(k,100)
        self.assertIsNone(m.NoRedirect().redirect_request(None))

    def test_authenticated_index_selection(self):
        data=('Package: bubblewrap\nArchitecture: amd64\nVersion: '+m.VERSION+'\nFilename: '+m.PACKAGE+
              '\nSize: '+str(m.PKG_SIZE)+'\nSHA256: '+m.PKG_SHA)
        for x in (data, data+'\n\n'+data, data.replace('amd64','arm64'), data+'\nVersion: other'):
            z=lzma.compress(x.encode())
            args=z,hashlib.sha256(z).hexdigest(),len(z)
            if x==data: m.check_index(*args)
            else:
                with self.assertRaises(ValueError): m.check_index(*args)
        with self.assertRaises(ValueError): m.check_index(z,'0'*64,len(z))
        with self.assertRaises(ValueError): m.index_descriptor('SHA256: unsupported')

    def test_wrong_package_fails_before_dpkg(self):
        with patch.object(m.subprocess,'run',side_effect=AssertionError):
            with self.assertRaises(ValueError): m.package_binary(b'x'*m.PKG_SIZE,Path('/'))

    def test_bad_structure(self):
        for kind,mode in [(tarfile.SYMTYPE,0o755),(tarfile.REGTYPE,0o4755)]:
            stream=io.BytesIO()
            with tarfile.open(fileobj=stream,mode='w') as tar:
                item=tarfile.TarInfo('./usr/bin/bwrap');item.type=kind;item.mode=mode;tar.addfile(item)
            stream.seek(0)
            with tarfile.open(fileobj=stream) as tar:
                with self.assertRaises(ValueError): m.member_bytes(tar)

    def test_unprivileged_atomic_no_replace(self):
        data=b'fixed local synthetic bytes'
        with tempfile.TemporaryDirectory() as root, patch.object(place,'SIZE',len(data)), patch.object(place,'DIGEST',hashlib.sha256(data).hexdigest()):
            directory=os.open(root,place.DIRECTORY);prev=os.umask(0o022)
            try:
                place.place(directory,data,os.getuid(),os.getgid())
                self.assertEqual(place.existing(directory,os.getuid(),os.getgid()).st_size,len(data))
                with self.assertRaises(ValueError): place.place(directory,data,os.getuid(),os.getgid())
                self.assertEqual((Path(root)/'bwrap').read_bytes(),data)
            finally: os.close(directory);os.umask(prev)

    def test_reject_symlink_and_race(self):
        data=b'unit'
        with tempfile.TemporaryDirectory() as td, patch.object(place,'SIZE',4), patch.object(place,'DIGEST',hashlib.sha256(data).hexdigest()):
            root=Path(td);node=root/'bwrap';node.symlink_to(root/'missing')
            directory=os.open(root,place.DIRECTORY)
            try:
                with self.assertRaises(OSError):place.existing(directory,os.getuid(),os.getgid())
                node.unlink()
                link=os.link
                def competing(*args,**kwargs):
                    node.write_bytes(b'competing')
                    link(*args,**kwargs)
                prev=os.umask(0o022)
                try:
                    with patch.object(place.os,'link',competing), self.assertRaises(FileExistsError):place.place(directory,data,os.getuid(),os.getgid())
                finally:os.umask(prev)
                self.assertEqual(node.read_bytes(),b'competing')
            finally:os.close(directory)

    def test_privileged_helper_pin(self):
        self.assertEqual(hashlib.sha256(Path(place.__file__).read_bytes()).hexdigest(),m.HELPER)


if __name__=='__main__':
    unittest.main()
