"""Called only by the admitted coordinator. stdout is private until reconstruction."""
import json
import os
import signal
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from distribution import VERSIONS, download, extract, require
from isolate import command


def main():
    op, version, root, *args = sys.argv[1:]
    require(version in VERSIONS)
    root = Path(root)
    require(root.is_absolute() and root.resolve() == root and root.stat().st_uid == os.getuid()
            and root.stat().st_mode & 0o777 == 0o700)
    os.umask(0o077)
    part = root / version
    if op == "prepare" and not args:
        signal.alarm(180)
        part.mkdir(mode=0o700)
        archive = part / "download.zip"
        a = download(version, archive)
        b = extract(archive, part / "dist")
        archive.unlink()
        print(json.dumps({"archive": a, "binary": b}))
    elif op == "boundary" and len(args) == 1:
        dummy = root / "empty"
        dummy.mkdir(mode=0o700)
        argv = command(Path(args[0]).resolve(strict=True), dummy, (Path.cwd() / "tools").resolve(strict=True),
                       version, None, None, probe=True)
        os.execve(argv[0], argv, {})
    elif op == "closed" and len(args) == 3:
        node, digest, scope = args
        argv = command(Path(node).resolve(strict=True), part / "dist" / "chrome-linux64",
                       (Path.cwd() / "tools").resolve(strict=True), version, digest, scope)
        os.execve(argv[0], argv, {})  # no runner tokens, proxy config, sockets or env passed in
    else:
        raise ValueError()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)

