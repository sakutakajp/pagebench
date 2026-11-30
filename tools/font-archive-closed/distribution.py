"""One unauthenticated GET, fixed first-party metadata, private extraction."""
import hashlib
import http.client
import json
import os
import re
import ssl
import stat
import struct
import time
import zipfile
from pathlib import Path

VERSIONS = ("158.0.8127.36", "158.0.8127.88")
HOST = "storage.googleapis.com"
META = Path(__file__).parent / "metadata"
HASHES = ("7a446fd431d3eb3d933c11ee747361c40732baf0e1e414e1139d97e8ec891ebb",
          "f3e9a5ff9417a073c0f6b4e88019ac420c5a57408e7a151128c639de73819d67")
ZIP_LIMIT = 256 << 20
EXPANDED_LIMIT = 1024 << 20
BLOCK = 256 << 10


def require(condition):
    if not condition:
        raise ValueError("UNVERIFIED")


def target(version):
    require(version in VERSIONS)
    data = (META / (version + ".json")).read_bytes()
    require(hashlib.sha256(data).hexdigest() == HASHES[VERSIONS.index(version)])
    descriptor = json.loads(data)
    path = f"/chrome-for-testing-public/{version}/linux64/chrome-linux64.zip"
    require(descriptor["version"] == version and descriptor["revision"] == "1727472")
    require([e for e in descriptor["downloads"]["chrome"] if e["platform"] == "linux64"]
            == [{"platform": "linux64", "url": "https://" + HOST + path}])
    return path


def download(version, archive, connect=http.client.HTTPSConnection):
    path = target(version)
    deadline = time.monotonic() + 150
    conn = connect(HOST, port=443, timeout=12, context=ssl.create_default_context())
    try:
        conn.request("GET", path, headers={"Accept-Encoding": "identity"})
        with conn.getresponse() as reply:
            sizes = reply.headers.get_all("Content-Length", [])
            require(reply.status == 200 and len(sizes) == 1 and
                    re.fullmatch(r"[1-9][0-9]{0,8}", sizes[0]) and
                    int(sizes[0]) <= ZIP_LIMIT and not reply.getheader("Transfer-Encoding") and
                    reply.getheader("Content-Encoding", "identity").lower() == "identity")
            count = 0
            digest = hashlib.sha256()
            with archive.open("xb") as dest:
                while True:
                    require(time.monotonic() < deadline)
                    chunk = reply.read(BLOCK)
                    if not chunk:
                        break
                    count += len(chunk)
                    require(count <= int(sizes[0]))
                    digest.update(chunk)
                    dest.write(chunk)
            require(count == int(sizes[0]))
            return digest.hexdigest()
    finally:
        conn.close()


def extract(archive, destination):
    # CfT does not require Zip64 here. Bound central allocation before parsing.
    with archive.open("rb") as stream:
        require(22 <= archive.stat().st_size <= ZIP_LIMIT)
        stream.seek(-22, 2)
        sig, disk, start, local, total, size, offset, comment = struct.unpack("<4s4H2LH", stream.read(22))
        require(sig == b"PK\x05\x06" and disk == start == comment == 0 and
                1 <= local == total <= 4096 and size <= 2 << 20 and
                offset + size + 22 == archive.stat().st_size)
    destination.mkdir(mode=0o700)
    seen = set()
    expanded = 0
    binary_digest = None
    with zipfile.ZipFile(archive) as z:
        require(len(z.infolist()) == total)
        for member in z.infolist():
            name = member.orig_filename
            parts = name.rstrip("/").split("/")
            require(len(name) <= 320 and len(parts) <= 16 and name == member.filename and
                    parts[0] == "chrome-linux64" and
                    all(re.fullmatch(r"[A-Za-z0-9_.+ -]{1,140}", p) and p not in (".", "..") for p in parts))
            key = tuple(parts)
            require(key not in seen and not member.flag_bits & 1 and
                    member.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED))
            seen.add(key)
            mode = member.external_attr >> 16
            kind = stat.S_IFMT(mode)
            require(kind in (0, stat.S_IFDIR if member.is_dir() else stat.S_IFREG))
            out = destination.joinpath(*parts)
            expanded += member.file_size
            require(expanded <= EXPANDED_LIMIT)
            if member.is_dir():
                require(member.file_size == 0 and z.read(member) == b"")
                out.mkdir(mode=0o700, parents=True, exist_ok=True)
                continue
            require(len(parts) >= 2)
            out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            n = 0
            h = hashlib.sha256()
            with z.open(member) as src, out.open("xb") as dst:
                while chunk := src.read(BLOCK):
                    n += len(chunk)
                    require(n <= member.file_size)
                    dst.write(chunk)
                    h.update(chunk)
            require(n == member.file_size)
            out.chmod(0o500 if mode & 0o111 else 0o400)
            if parts == ["chrome-linux64", "chrome"]:
                with out.open("rb") as f:
                    elf = f.read(64)
                require(len(elf) == 64 and elf[:6] == b"\x7fELF\x02\x01" and
                        elf[16:18] in (b"\x02\x00", b"\x03\x00") and elf[18:20] == b"\x3e\x00" and mode & 0o111)
                binary_digest = h.hexdigest()
    require(binary_digest and all(("chrome-linux64", p) in seen for p in
                                  ("chrome_crashpad_handler", "icudtl.dat", "resources.pak")))
    return binary_digest

