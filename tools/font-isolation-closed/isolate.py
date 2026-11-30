"""Build an unprivileged throwaway namespace. No host network or runner home mount."""
import os
import stat
from pathlib import Path

from distribution import require


def command(node, browser, tools, version, digest, scope, probe=False, mark=None):
    wrap = Path("/usr/bin/bwrap")
    if mark:
        mark(b"F")
    try:
        s = wrap.lstat()
    except OSError as err:
        if mark:
            mark(b"M" if isinstance(err, FileNotFoundError) else b"S")
        raise
    def tested(ok, code):
        if not ok and mark:
            mark(code)
        return ok

    require(tested(os.getuid() != 0, b"U") and tested(stat.S_ISREG(s.st_mode), b"T")
            and tested(s.st_uid == 0, b"O") and tested(not s.st_mode & (stat.S_ISUID | stat.S_ISGID | 0o022), b"P"))
    if mark:
        mark(b"V")
    args = [str(wrap), "--unshare-all", "--unshare-user", "--unshare-net",
            "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/dev/shm", "--tmpfs", "/tmp",
            "--dir", "/tmp/home", "--dir", "/etc", "--dir", "/work", "--dir", "/runtime"]
    for name in ("ld.so.cache", "fonts", "localtime", "passwd", "group"):
        entry = Path("/etc", name)
        if entry.exists():
            args.extend(["--ro-bind", str(entry.resolve()), "/etc/" + name])
    args += ["--ro-bind", str(tools), "/work/tools",
                   "--ro-bind", str(node), "/runtime/node",
                   "--ro-bind", str(browser), "/cft", "--chdir", "/work",
                   "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp/home",
                   "--setenv", "TMPDIR", "/tmp", "--setenv", "LANG", "C",
                   "--setenv", "CHROME_PATH", "/cft/chrome",
                   "--", "/runtime/node", "--unhandled-rejections=strict",
                   ("/work/tools/font-isolation-closed/probe-bootstrap.mjs" if probe
                    else "/work/tools/font-isolation-closed/inner.mjs")]
    return args + (["--boundary"] if probe else [version, digest, scope]) + [os.readlink("/proc/self/ns/net")]

