import sqlite3
from datetime import datetime
from pathlib import Path

from .config import db_path, load_config


def make_backup(keep: int = 60, prefix: str = "nerotech"):
    """Copy the live database to the backup folder using SQLite's safe online backup."""
    cfg = load_config()
    src_path = db_path(cfg)
    if not cfg.get("backup_dir") or not src_path.exists():
        return None
    dest_dir = Path(cfg["backup_dir"])
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    for old in sorted(dest_dir.glob("nerotech-*.sqlite3"))[:-keep]:
        old.unlink(missing_ok=True)
    return dest


def list_backups():
    folder = load_config().get("backup_dir")
    if not folder or not Path(folder).exists():
        return []
    rows = []
    for f in sorted(Path(folder).glob("nerotech-*.sqlite3"), reverse=True):
        st = f.stat()
        rows.append({"name": f.name, "mb": round(st.st_size / 1048576, 2),
                     "time": datetime.fromtimestamp(st.st_mtime)})
    return rows


class RestoreError(Exception):
    pass


def validate_backup(path):
    """Raise RestoreError unless `path` is an intact Nerotech database."""
    try:
        con = sqlite3.connect(str(path))
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RestoreError("ملف النسخة الاحتياطية تالف.")
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
    except sqlite3.DatabaseError:
        raise RestoreError("الملف ده مش قاعدة بيانات صالحة.")
    if not {"auth_user", "core_item"} <= tables:
        raise RestoreError("الملف ده مش نسخة احتياطية من نيروتك.")


def restore_into(src_path, dest_path):
    """Copy a backup over the live database using SQLite's online backup (safe even if it is open)."""
    validate_backup(src_path)
    Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(src_path))
    dst = sqlite3.connect(str(dest_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
