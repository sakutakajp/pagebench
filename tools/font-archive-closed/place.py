"""The privileged operation. Fixed destination, no network, no package parser."""
import errno
import hashlib
import os
import stat
import sys

SIZE = 72160
DIGEST = "e318903862396f96de3df57264e0158682b952fd3fb53ac23d876413e7b30f71"
DIRECTORY = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC


def require(condition):
    if not condition:
        raise ValueError()


def exact_binary(data):
    return len(data) == SIZE and hashlib.sha256(data).hexdigest() == DIGEST


def verify_fd(fd, uid, gid):
    st = os.fstat(fd)
    require(stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o755)
    require(st.st_uid == uid and st.st_gid == gid and st.st_size == SIZE)
    require("security.capability" not in os.listxattr(fd))
    require(exact_binary(os.pread(fd, SIZE + 1, 0)))
    return st


def trusted_bin():
    fd = os.open("/", DIRECTORY)
    try:
        for name in (None, "usr", "bin"):
            if name:
                nxt = os.open(name, DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = nxt
            s = os.fstat(fd)
            require(s.st_uid == 0 and s.st_gid == 0 and not s.st_mode & 0o022)
        return fd
    except BaseException:
        os.close(fd)
        raise


def existing(directory, uid, gid):
    try:
        fd = os.open("bwrap", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
    except FileNotFoundError:
        return None
    try:
        return verify_fd(fd, uid, gid)
    finally:
        os.close(fd)


def place(directory, data, uid, gid):
    require(exact_binary(data) and existing(directory, uid, gid) is None)
    # An unnamed inode avoids exposing incomplete bytes. linkat cannot replace.
    fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o755, dir_fd=directory)
    try:
        require(os.write(fd, data) == SIZE)
        os.fsync(fd)
        before = verify_fd(fd, uid, gid)
        proc = os.open("/proc/self/fd", DIRECTORY)
        try:
            os.link(str(fd), "bwrap", src_dir_fd=proc, dst_dir_fd=directory, follow_symlinks=True)
        finally:
            os.close(proc)
        after = existing(directory, uid, gid)
        require(after and os.path.samestat(before, after))
    finally:
        os.close(fd)


def main():
    require(len(sys.argv) == 1 and os.geteuid() == os.getegid() == 0)
    data = sys.stdin.buffer.read(SIZE + 1)
    require(exact_binary(data))
    os.umask(0o022)
    directory = trusted_bin()
    try:
        place(directory, data, 0, 0)
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)
