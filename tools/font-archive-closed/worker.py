"""Called only by the admitted coordinator. stdout is private until reconstruction."""
import errno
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
    mark = None
    if op == "boundary":
        try:
            os.set_inheritable(3, False)
        except OSError as err:
            if err.errno != errno.EBADF:
                raise
        else:
            def mark(value):
                try:
                    os.write(3, value)
                except OSError:
                    pass
            mark(b"A")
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
                       version, None, None, probe=True, mark=mark)
        if mark:
            mark(b"H")
        try:
            os.execve(argv[0], argv, {})
        except OSError:
            if mark:
                mark(b"X")
            raise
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

