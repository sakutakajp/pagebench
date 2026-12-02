"""Read only. Validate a fixed signed repository snapshot, optionally inspect a local deb."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
from email.parser import Parser

ROOT = Path(__file__).resolve().parent
PRIMARY = "EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796"
ASSET_MANIFEST = "bba2569388da8fd19d0fdb6d36b90567aefaeb685340b8ea5dbf396d58269abd"
SIGNER = "0E225917414670F4442C250DFD533C07C264648F"
KEY_SHA = "5279f80f139fcf962ac44abc4b79b67d14807c8f5a6d9ec8e9e3f7023532961d"
RELEASE_SHA = "017856f10b6973a5da83e0caf811f3b74057a5bc16345a882c0059ff1d0d2edf"
INDEX_SHA = "84ddf0666e6643d110d28421c471345154d445f446435b004f5bdc42c70f2faa"
PACKAGE = "google-chrome-stable"
VERSION = "158.0.8127.107-1"
FILE = f"pool/main/g/{PACKAGE}/{PACKAGE}_{VERSION}_amd64.deb"
SIZE = 152350628
DIGEST = "fad824640cf22c30d0107952e4fa725da307e249e3401ffce67106e9229d6c78"
OLD = "08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
REQUIRED = ("chrome", "chrome_crashpad_handler", "icudtl.dat", "resources.pak",
            "chrome_100_percent.pak", "chrome_200_percent.pak", "v8_context_snapshot.bin", "locales/en-US.pak")
OPTIONAL = ("libEGL.so", "libGLESv2.so", "libvk_swiftshader.so", "libvulkan.so.1",
            "vk_swiftshader_icd.json", "snapshot_blob.bin")


def check(test, reason):
    if not test:
        raise ValueError(reason)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def verify_snapshot(root):
    for file, pin in (("google.gpg", KEY_SHA), ("InRelease", RELEASE_SHA),):
        check(digest((root / file).read_bytes()) == pin, "snapshot " + file)
    with tempfile.TemporaryDirectory() as folder:
        # Use only the active primary and its bound subkeys. Public data only; no ambient keyring.
        env = {"GNUPGHOME": folder, "LC_ALL": "C", "PATH": "/usr/bin:/bin"}
        gpg = ["/usr/bin/gpg", "--no-options", "--batch", "--no-autostart", "--homedir", folder]
        keyring = root / "google.gpg"
        authenticated = Path(folder) / "Release"
        result = subprocess.run(gpg + ["--no-auto-key-retrieve", "--no-default-keyring", "--keyring", keyring,
                                       "--status-fd", "1", "--output", authenticated, "--decrypt", root / "InRelease"],
                                env=env, check=True, capture_output=True)
        statuses = [line.split() for line in result.stdout.decode("ascii").splitlines()]
        valid, = [fields[2:] for fields in statuses if fields[:2] == ["[GNUPG:]", "VALIDSIG"]]
        check(valid[0] == SIGNER and valid[-1] == PRIMARY and valid[7] == "8", "pinned SHA256 signature")
        check(not any(fields[1] in ("BADSIG","ERRSIG","EXPKEYSIG","EXPSIG","REVKEYSIG","NO_PUBKEY")
                      for fields in statuses if len(fields) > 1), "invalid signature")
        release = Parser().parsestr(authenticated.read_text(encoding="ascii"))
    for k, v in {"Origin": "Google LLC", "Label": "Google", "Suite": "stable", "Codename": "stable",
                 "Components": "main", "Date": "Tue, 01 Dec 2026 21:28:32 UTC"}.items():
        check(release.get_all(k) == [v], "signed " + k)
    check(len(release.get_all("Architectures", [])) == 1 and "amd64" in release["Architectures"].split(), "arch")
    with gzip.open(root / "Packages.gz", "rb") as f:
        idx = f.read(6210)
    check(len(idx) == 6209 and digest(idx) == INDEX_SHA, "Packages")
    check(len(release.get_all("SHA256", [])) == 1, "index section")
    rows = [line.split() for line in release["SHA256"].splitlines() if line.strip()]
    check([r for r in rows if r[-1] == "main/binary-amd64/Packages"] ==
          [[digest(idx), str(len(idx)), "main/binary-amd64/Packages"]], "index binding")
    records = [Parser().parsestr(p) for p in idx.decode().strip().split("\n\n")]
    row, = [p for p in records if p.get_all("Package") == [PACKAGE] and p.get_all("Architecture") == ["amd64"]]
    for k, v in {"Version": VERSION, "Filename": FILE, "Size": str(SIZE), "SHA256": DIGEST}.items():
        check(row.get_all(k) == [v], "deb binding " + k)
    return dict(primary=PRIMARY, signedReleaseSha256=RELEASE_SHA, indexSha256=INDEX_SHA, version=VERSION,
                debSha256=DIGEST, bytes=SIZE, filename=FILE)


def inspect(path, dest=None):
    # A private copy binds the bytes consumed by dpkg-deb to the bytes that were hashed.
    with tempfile.TemporaryDirectory() as folder:
        deb = Path(folder) / "fixed.deb"
        h = hashlib.sha256()
        count = 0
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src, deb.open("xb") as out:
            info = os.fstat(src.fileno())
            check(stat.S_ISREG(info.st_mode) and info.st_size == SIZE, "package length")
            while b := src.read(1 << 20):
                count += len(b)
                check(count <= SIZE, "package length")
                h.update(b)
                out.write(b)
        check(count == SIZE and h.hexdigest() == DIGEST, "package SHA256")
        for field, value in (("Package", PACKAGE), ("Version", VERSION), ("Architecture", "amd64")):
            actual = subprocess.check_output(["/usr/bin/dpkg-deb", "-f", deb, field], timeout=10)
            check(actual == (value + "\n").encode(), "deb control")
        assets = dict.fromkeys(REQUIRED + OPTIONAL)
        prefix = "./opt/google/chrome/"
        total = 0
        proc = subprocess.Popen(["/usr/bin/timeout", "90", "/usr/bin/dpkg-deb", "--fsys-tarfile", deb],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
                for n, member in enumerate(tar, 1):
                    total += member.size
                    check(n <= 10000 and 0 <= member.size and total <= 2**30, "tar bounds")
                    parts = member.name.removeprefix("./").split("/")
                    check(not member.name.startswith("/") and ".." not in parts and "\\" not in member.name, "package path")
                    if not member.name.startswith(prefix):
                        continue
                    name = member.name[len(prefix):]
                    if name not in assets:
                        continue
                    check(assets[name] is None and member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                          and 0 < member.size <= 450000000 and member.uid == 0 and not member.mode & 0o6022, "asset")
                    with tar.extractfile(member) as f:
                        first = f.read(64)
                        if name in ("chrome", "chrome_crashpad_handler"):
                            check(member.mode & 0o111 and first[:6] == b"\x7fELF\x02\x01" and
                                  first[18:20] == b"\x3e\x00", "host elf")
                        check(not first.startswith((b"!<arch>\n", b"PK\x03\x04", b"\xfd7zXZ", b"\x1f\x8b", b"BZh")), "nested asset")
                        h = hashlib.sha256(first)
                        size = len(first)
                        from contextlib import nullcontext
                        output = None if dest is None else dest / name
                        if output is not None:
                            output.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
                        with (output.open("xb") if output else nullcontext()) as writer:
                            if writer: writer.write(first)
                            while chunk := f.read(1 << 20):
                                h.update(chunk)
                                size += len(chunk)
                                if writer: writer.write(chunk)
                        if output: output.chmod(0o400)
                        check(size == member.size, "asset length")
                    assets[name] = dict(bytes=size, sha256=h.hexdigest())
            check(len(proc.stdout.read(1 << 20)) < 1 << 20 and proc.wait(timeout=10) == 0, "tar end")
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
            proc.wait()
    check(all(assets[n] for n in REQUIRED), "required asset missing")
    known = (ROOT / "runtime-assets.json").read_bytes()
    check(digest(known) == ASSET_MANIFEST and assets == json.loads(known), "runtime asset SHA256")
    return dict(runtimeManifestSha256=ASSET_MANIFEST, signer=SIGNER, assets=assets, legacyExecutableMatch=assets["chrome"]["sha256"] == OLD,
                cdpProductVerified=False, rendererSandboxVerified=False, release=False)
