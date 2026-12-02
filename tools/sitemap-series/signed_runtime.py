"""Read only validated dependency files when copying into a new isolated browser root."""
import hashlib
import json
import os
from pathlib import Path
import stat

BASE = Path(__file__).resolve().parents[1] / "signed-stable"
PROFILE = json.loads((BASE / "profile.json").read_bytes())
IDENTITY = {"profile": PROFILE["series"], "product": PROFILE["product"], "binary": PROFILE["binary"]}


def asset_dir():
    return Path(os.environ["RUNNER_TEMP"]) / "pb-signed-stable-107"


def copy_assets(root):
    from runtime import ASSETS, OPTIONAL, CHROME, Stop, put
    raw = (BASE / "runtime-assets.json").read_bytes()
    pins = json.loads(raw)
    base = asset_dir()
    if (hashlib.sha256(raw).hexdigest() != PROFILE["assets"] or set(pins) != set(ASSETS + OPTIONAL)
            or not base.is_absolute() or base.resolve() != base or not base.is_dir()):
        raise Stop("PACKAGE_ASSET")
    elfs = []
    for name, expected in pins.items():
        src = base / name
        if expected is None:
            if name not in OPTIONAL or os.path.lexists(src): raise Stop("PACKAGE_ASSET")
            continue
        if src.parent != src.parent.resolve(): raise Stop("PACKAGE_FILE")
        with os.fdopen(os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            info = os.fstat(f.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o400 or not 0 < info.st_size == expected["bytes"] <= 450000000):
                raise Stop("PACKAGE_FILE")
            data = f.read(info.st_size + 1)
        if len(data) != info.st_size or hashlib.sha256(data).hexdigest() != expected["sha256"]:
            raise Stop("PACKAGE_DIGEST")
        dest = put(root, CHROME / name, data, name in ("chrome", "chrome_crashpad_handler"))
        if data.startswith(b"\x7fELF"): elfs.append(dest)
    return elfs


def configure(producer):
    import fixture_checks
    import protocol
    import runtime
    from font_roles import install_font
    from single import Single
    producer.IDENTITY = IDENTITY.copy()
    producer.PRODUCT = PROFILE["product"]
    service = producer.service
    service.BINARY = asset_dir() / "chrome"
    service.EXPECTED_ELF = producer.BINARY = PROFILE["binary"]
    Single.expected_product = protocol.Wire.expected_product = fixture_checks.PRODUCT = PROFILE["product"]
    def build(root, native, evidence):
        binary = runtime.build(root, native, evidence, copy_assets)
        install_font(root)
        return binary
    service.build = build
