"""Nonprivileged, fixed Noble amd64 archive verification. No package installation."""
import hashlib
import io
import lzma
import os
import platform
import re
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent))
import place

BASE = "https://archive.ubuntu.com/ubuntu/"
POCKET = "dists/noble-security/"
INDEX = "main/binary-amd64/Packages.xz"
VERSION = "0.9.0-1ubuntu0.3"
PACKAGE = "pool/main/b/bubblewrap/bubblewrap_" + VERSION + "_amd64.deb"
PKG_SHA = "2461f1beee9cb04c8942739fe1a2b37e7b7c2a3d518f0779dc75f9245baa3094"
PKG_SIZE = 50436
SIGNER = "F6ECB3762474EDA9D21B7022871920D1991BC93C"
KEYRING = Path("/usr/share/keyrings/ubuntu-archive-keyring.gpg")
HELPER = "15c30669fc7b931e0d002898d417a5ebfa8d930b2c66e28cdc171ab4d08c104b"
MAX_AGE = 48 * 3600
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
require = place.require


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(path, limit):
    require(path in (POCKET + "InRelease", PACKAGE) or
            re.fullmatch(POCKET + r"main/binary-amd64/by-hash/SHA256/[0-9a-f]{64}", path))
    url = BASE + path
    req = Request(url, headers={"Accept-Encoding": "identity"}, method="GET")
    with build_opener(NoRedirect()).open(req, timeout=12) as reply:
        require(reply.status == 200 and reply.geturl() == url and
                reply.headers.get("Content-Encoding", "identity").lower() == "identity")
        lengths = reply.headers.get_all("Content-Length") or []
        require(not lengths or (len(lengths) == 1 and re.fullmatch(r"[1-9][0-9]{0,7}", lengths[0])
                                and int(lengths[0]) <= limit))
        data = reply.read(limit + 1)
        require(0 < len(data) <= limit and (not lengths or len(data) == int(lengths[0])))
        return data


def unique(values):
    require(len(values) == 1)
    return values[0]


def field(text, name):
    return unique(re.findall("^" + re.escape(name) + r":[ \t]*(.*)$", text, re.M))


def date_value(value):
    dt = parsedate_to_datetime(value)
    require(dt.tzinfo is not None and dt.utcoffset() == timezone.utc.utcoffset(dt))
    return dt.timestamp()


def signed_release(data, ring, tmp):
    require(data.startswith(b"-----BEGIN PGP SIGNED MESSAGE-----\n") and
            data.count(b"-----BEGIN PGP SIGNATURE-----") == 1 and
            data.rstrip().endswith(b"-----END PGP SIGNATURE-----"))
    p = subprocess.run(["/usr/bin/gpg", "--no-options", "--batch", "--no-tty",
                        "--homedir", str(tmp), "--no-auto-key-retrieve", "--no-default-keyring",
                        "--keyring", str(ring), "--status-fd", "2", "--output", "-", "--decrypt"],
                       input=data, capture_output=True, timeout=10, env=ENV, check=True)
    status = re.findall(rb"^\[GNUPG:\] (.+)$", p.stderr, re.M)
    require(all(line.split()[0] in {b"PLAINTEXT", b"NEWSIG", b"KEY_CONSIDERED", b"SIG_ID", b"GOODSIG",
                                     b"VALIDSIG", b"TRUST_UNDEFINED", b"TRUST_FULLY", b"TRUST_ULTIMATE"}
                for line in status))
    sig = unique([line.decode().split() for line in status if line.startswith(b"VALIDSIG ")])
    require(len(sig) == 11 and sig[1] == sig[10] == SIGNER and sig[8] in ("8", "9", "10"))
    return p.stdout.decode("utf-8"), int(sig[3]), int(sig[4])


def release_window(release, created, expires, now):
    require(field(release, "Origin") == field(release, "Label") == "Ubuntu")
    require(field(release, "Codename") == "noble" and field(release, "Suite") == "noble-security")
    require("amd64" in field(release, "Architectures").split() and "main" in field(release, "Components").split())
    date = date_value(field(release, "Date"))
    valid_until = re.findall(r"^Valid-Until:[ \t]*(.*)$", release, re.M)
    require(len(valid_until) <= 1)
    deadline = min(date + MAX_AGE, created + MAX_AGE)
    if valid_until:
        deadline = min(deadline, date_value(valid_until[0]))
    if expires:
        deadline = min(deadline, expires)
    require(date <= now and created <= now < deadline)
    return deadline


def index_descriptor(release):
    sections = release.split("\nSHA256:\n")
    require(len(sections) == 2)
    entries = sections[1].splitlines()
    rows = []
    for line in entries:
        if not line.startswith(" "):
            break
        words = line.split()
        if len(words) == 3 and words[2] == INDEX:
            rows.append(words)
    sha, size, _ = unique(rows)
    require(re.fullmatch(r"[0-9a-f]{64}", sha) and size.isdecimal() and 0 < int(size) <= 12 << 20)
    return sha, int(size)


def check_index(data, digest, size):
    require(len(data) == size and hashlib.sha256(data).hexdigest() == digest)
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 << 20)
    uncompressed = dec.decompress(data, max_length=64 << 20)
    require(dec.eof and not dec.unused_data)
    rows = [v for v in uncompressed.decode().split("\n\n") if re.search(r"^Package: bubblewrap$", v, re.M)]
    row = unique(rows)
    for key, expected in {"Package":"bubblewrap", "Architecture":"amd64", "Version":VERSION,
                          "Filename":PACKAGE, "Size":str(PKG_SIZE), "SHA256":PKG_SHA}.items():
        require(field(row, key) == expected)


def member_bytes(tar):
    member = unique([m for m in tar.getmembers() if m.name == "./usr/bin/bwrap"])
    require(member.isreg() and not member.linkname and not member.pax_headers and member.size == place.SIZE and
            (member.uid, member.gid, member.mode) == (0, 0, 0o755))
    data = tar.extractfile(member).read()
    require(place.exact_binary(data) and data[:6] == b"\x7fELF\x02\x01" and data[18:20] == b"\x3e\x00")
    return data


def package_binary(deb, tmp):
    require(len(deb) == PKG_SIZE and hashlib.sha256(deb).hexdigest() == PKG_SHA)
    path = tmp / "verified.deb"
    with path.open("xb") as f:
        f.write(deb)
    def dpkg(*args):
        return subprocess.run(["/usr/bin/dpkg-deb", *args], capture_output=True, check=True,
                              timeout=10, env=ENV).stdout
    require(dpkg("-f", str(path), "Package", "Version", "Architecture").splitlines() ==
            [b"Package: bubblewrap", ("Version: " + VERSION).encode(), b"Architecture: amd64"])
    with tarfile.open(fileobj=io.BytesIO(dpkg("--fsys-tarfile", str(path))), mode="r:") as tar:
        return member_bytes(tar)


class Stop(Exception):
    pass


def stage(code, fn, *args):
    try:
        return fn(*args)
    except Exception:
        raise Stop(code) from None


def supported():
    values = platform.freedesktop_os_release()
    require(os.getuid() != 0 and values.get("ID") == "ubuntu" and values.get("VERSION_ID") == "24.04" and
            values.get("VERSION_CODENAME") == "noble" and platform.machine() == "x86_64")
    s = KEYRING.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022)


def provision(binary):
    helper = Path(__file__).with_name("place.py").read_bytes()
    require(hashlib.sha256(helper).hexdigest() == HELPER)
    # Isolated Python consumes immutable helper bytes as -c, and hashes stdin itself.
    subprocess.run(["/usr/bin/sudo", "-n", "--", "/usr/bin/python3", "-ISB", "-c", helper.decode()],
                   input=binary, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
                   cwd="/", env=ENV, check=True)


def setup(tmp):
    stage("HOST_PREREQUISITE", supported)
    directory = stage("DESTINATION_UNCONFIRMED", place.trusted_bin)
    try:
        before = stage("DESTINATION_UNCONFIRMED", place.existing, directory, 0, 0)
        signed = stage("ARCHIVE_FETCH_FAILED", get, POCKET + "InRelease", 1 << 20)
        release, signed_at, expires = stage("SIGNATURE_UNCONFIRMED", signed_release, signed, KEYRING, tmp)
        deadline = stage("RELEASE_UNCONFIRMED", release_window, release, signed_at, expires, time.time())
        digest, size = stage("INDEX_UNCONFIRMED", index_descriptor, release)
        packed = stage("ARCHIVE_FETCH_FAILED", get, POCKET + "main/binary-amd64/by-hash/SHA256/" + digest, size)
        stage("INDEX_UNCONFIRMED", check_index, packed, digest, size)
        deb = stage("ARCHIVE_FETCH_FAILED", get, PACKAGE, PKG_SIZE)
        binary = stage("PACKAGE_UNCONFIRMED", package_binary, deb, tmp)
        stage("RELEASE_UNCONFIRMED", require, max(date_value(field(release,"Date")),signed_at) <= time.time() < deadline)
        if before is None:
            stage("PLACEMENT_UNCONFIRMED", provision, binary)
        after = stage("READBACK_UNCONFIRMED", place.existing, directory, 0, 0)
        stage("READBACK_UNCONFIRMED", require, after and (before is None or os.path.samestat(before, after)))
        return "PLACED_VERIFIED" if before is None else "EXISTING_VERIFIED"
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 1)
        signal.alarm(85)
        with tempfile.TemporaryDirectory() as private:
            result = setup(Path(private))
        print(result)
    except Stop as error:
        print(error.args[0])
        sys.exit(1)
    except Exception:
        print("UNKNOWN")
        sys.exit(1)
