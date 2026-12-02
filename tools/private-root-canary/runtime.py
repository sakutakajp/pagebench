"""Assemble a throwaway root of regular files. No mounts, package scripts, or browser execution."""
import hashlib
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

PKG = Path("/var/lib/dpkg/info/google-chrome-stable.md5sums")
CHROME = Path("/opt/google/chrome")
LIB = Path("/usr/lib/x86_64-linux-gnu")
LOADER = Path("/lib64/ld-linux-x86-64.so.2")
ASSETS = ("chrome", "chrome_crashpad_handler", "icudtl.dat", "resources.pak",
          "chrome_100_percent.pak", "chrome_200_percent.pak", "v8_context_snapshot.bin",
          "locales/en-US.pak")
OPTIONAL = ("libEGL.so", "libGLESv2.so", "libvk_swiftshader.so", "libvulkan.so.1",
            "vk_swiftshader_icd.json", "snapshot_blob.bin")
NEEDED = re.compile(r"Shared library: \[([A-Za-z0-9_.+-]+)\]")
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


class Stop(Exception):
    pass


def put(root, target, contents, executable=False):
    if not target.is_absolute() or ".." in target.parts:
        raise Stop("ROOT_LAYOUT")
    dest = root / target.relative_to("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() or dest.is_symlink():
        raise Stop("ROOT_COLLISION")
    with dest.open("xb") as file:
        file.write(contents)
    dest.chmod(0o555 if executable else 0o444)
    return dest


def package_file(root, src, expected):
    # Compare the bytes actually copied to the installed package database.
    # This is image consistency checking, not independent package authentication.
    with os.fdopen(os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or not 0 < info.st_size <= 450_000_000:
            raise Stop("PACKAGE_FILE")
        data = file.read(info.st_size + 1)
    if len(data) != info.st_size or hashlib.md5(data, usedforsecurity=False).hexdigest() != expected:
        raise Stop("PACKAGE_DIGEST")
    return put(root, src, data, src.name in ("chrome", "chrome_crashpad_handler"))


def build(root, native, evidence, browser_assets=None):
    if browser_assets is None:
        browser_assets = installed_assets
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    for name in ("work", "tmp", "proc", "dev", "sys", "run/host", "etc", "home", "root", "var/tmp"):
        (root / name).mkdir(parents=True, exist_ok=True)
    elfs = browser_assets(root)
    put(root, Path("/canary"), native.read_bytes(), True)
    put(root, Path("/boundary"), evidence.encode("ascii"))
    put(root, Path("/usr/lib/os-release"), b'ID=ubuntu\nVERSION_ID="24.04"\n')
    put(root, Path("/etc/os-release"), (root / "usr/lib/os-release").read_bytes())
    put(root, Path("/etc/fonts/fonts.conf"),
        b'<fontconfig><dir>/usr/share/fonts</dir><cachedir>/tmp/font-cache</cachedir></fontconfig>')
    # Local fallback font for the internal Chrome status page.
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font_sums = Path("/var/lib/dpkg/info/fonts-dejavu-core.md5sums")
    if not font_sums.is_file() or font_sums.is_symlink() or font_sums.stat().st_uid or font_sums.stat().st_mode & 0o022:
        raise Stop("FONT_DATABASE")
    checks = dict((path, md5) for md5, path in (s.split(None, 1) for s in font_sums.read_text().splitlines()))
    package_file(root, font, checks.get(str(font).lstrip("/")))
    elf_closure(root, elfs)
    # DynamicUser must be able to traverse the tree regardless of caller umask.
    for folder, dirs, files in os.walk(root):
        for name in dirs:
            item=(Path(folder)/name).lstat()
            if not stat.S_ISDIR(item.st_mode) or item.st_uid!=os.getuid():
                raise Stop("ROOT_LAYOUT")
        for name in files:
            item=(Path(folder)/name).lstat()
            if (not stat.S_ISREG(item.st_mode) or item.st_nlink!=1 or item.st_uid!=os.getuid()
                    or stat.S_IMODE(item.st_mode) not in (0o444,0o555)):
                raise Stop("ROOT_LAYOUT")
        Path(folder).chmod(0o755)
    # Nothing else from the host is added, including no shell or auth configuration.
    return hashlib.sha256((root/"opt/google/chrome/chrome").read_bytes()).hexdigest()


def elf_closure(root, elfs, *, owner=0):
    interp = LOADER.resolve(strict=True)
    if interp.parent != LIB:
        raise Stop("LOADER")
    put(root, LOADER, interp.read_bytes(), True)
    copied = set()
    def library(name):
        if name in copied:
            return
        copied.add(name)
        if len(copied) > 300 or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*', name):
            raise Stop("LIBRARY_SET")
        parent=LIB
        if re.fullmatch(r"libpulsecommon-[0-9.]+[.]so",name):
            parent=LIB / "pulseaudio"
        if not (parent / name).is_file():
            raise Stop("LIBRARY_MISSING")
        src = (parent / name).resolve(strict=True)
        meta = src.stat()
        if (src.parent != parent or not stat.S_ISREG(meta.st_mode) or meta.st_uid != owner or
                meta.st_mode & 0o022 or meta.st_size > 80_000_000):
            raise Stop("LIBRARY_SOURCE")
        elfs.append(put(root, Path("/lib/x86_64-linux-gnu") / name, src.read_bytes(), True))
    for extra in ("libnssckbi.so", "libfreeblpriv3.so", "libsoftokn3.so"):
        library(extra)
    while elfs:
        elf = elfs.pop()
        info = subprocess.run(["/usr/bin/readelf", "-dW", elf], env=ENV,
                              capture_output=True, timeout=6, check=True).stdout.decode("ascii")
        for name in NEEDED.findall(info):
            library(name)


def installed_assets(root):
    if not PKG.is_file() or PKG.is_symlink() or PKG.stat().st_uid != 0 or PKG.stat().st_mode & 0o022:
        raise Stop("PACKAGE_DATABASE")
    sums = dict((path, md5) for md5, path in (s.split(None, 1) for s in PKG.read_text().splitlines()))
    elfs = []
    for name in ASSETS + OPTIONAL:
        src = CHROME / name
        checksum = sums.get(str(src).lstrip("/"))
        if checksum is None and name in OPTIONAL and not src.exists():
            continue
        if not checksum:
            raise Stop("PACKAGE_ASSET")
        dest = package_file(root, src, checksum)
        with dest.open("rb") as file:
            if file.read(4) == b"\x7fELF":
                elfs.append(dest)
    return elfs
