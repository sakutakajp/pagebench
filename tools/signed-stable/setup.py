"""The only dependency fetch. Never linked into a browser, broker, or page process."""
import hashlib
import http.client
import os
from pathlib import Path
import ssl
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify as v


def fetch(dest):
    conn = http.client.HTTPSConnection("dl.google.com", 443, timeout=15, context=ssl.create_default_context())
    try:
        deadline = time.monotonic() + 180
        conn.request("GET", "/linux/chrome/deb/" + v.FILE, headers={"Accept-Encoding": "identity"})
        with conn.getresponse() as response:
            v.check(response.status == 200 and response.headers.get_all("Content-Length") == [str(v.SIZE)]
                    and not response.headers.get_all("Transfer-Encoding") and
                    response.headers.get_all("Content-Encoding", []) in ([], ["identity"]), "download")
            total = 0
            h = hashlib.sha256()
            with dest.open("xb") as f:
                while block := response.read(min(1 << 20, v.SIZE - total + 1)):
                    total += len(block)
                    v.check(total <= v.SIZE and time.monotonic() <= deadline, "download bound")
                    h.update(block)
                    f.write(block)
            v.check(total == v.SIZE and h.hexdigest() == v.DIGEST, "download pin")
    finally:
        conn.close()


def prepare(run_temp, source=None):
    base = Path(run_temp)
    v.check(base.is_absolute() and base.resolve() == base and base.is_dir(), "temp")
    target = base / "pb-signed-stable-107"
    v.check(not os.path.lexists(target), "replay")
    v.verify_snapshot(v.ROOT)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        work = Path(tmp)
        if source is None:
            source = work / "fixed.deb"
            fetch(source)
        assets = work / "assets"
        assets.mkdir(mode=0o700)
        result = v.inspect(source, assets)
        v.check(not result["legacyExecutableMatch"] and result["assets"]["chrome"]["sha256"] ==
                "bc039eee5ef2b9e0314c9c3b04732d3aa8aef033869601542dceb96af71c87f5", "elf")
        assets.rename(target)


if __name__ == "__main__":
    try:
        v.check(len(sys.argv) == 1, "args")
        prepare(os.environ["RUNNER_TEMP"])
        print("SIGNED_STABLE_107_READY")
    except Exception:
        sys.exit("SIGNED_STABLE_SETUP_FAILED")
