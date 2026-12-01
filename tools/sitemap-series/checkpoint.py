"""Between sequential jobs transfer the closed SQLite snapshot and verify its externally pinned digest.
Requires the same coordinator's serialized ownership; a local snapshot is not remote authorization."""
from pathlib import Path
import sqlite3
from ledger import connect, need
from manifest import digest

def export(db,dest):
    dest=Path(dest)
    with dest.open('xb'):pass
    other=connect(dest)
    try:db.backup(other)
    finally:other.close()
    data=dest.read_bytes()
    need(len(data)<=12*1024*1024,'CHECKPOINT_LIMIT')
    return digest(data)

def reopen(path,pinned):
    path=Path(path)
    need(0<path.stat().st_size<=12*1024*1024 and digest(path.read_bytes())==pinned,'CHECKPOINT_PIN')
    db=connect(path)
    try:
        need(db.execute('PRAGMA quick_check').fetchall()==[('ok',)] and not db.execute('PRAGMA foreign_key_check').fetchall(),'CHECKPOINT_INTEGRITY')
    except BaseException:
        db.close()
        raise
    return db
