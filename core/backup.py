import sqlite3
from datetime import datetime
from pathlib import Path

from .config import db_path, load_config


def make_backup(keep: int = 60):
    """Copy the live database to the backup folder using SQLite's safe online backup."""
    cfg = load_config()
    src_path = db_path(cfg)
    if not cfg.get("backup_dir") or not src_path.exists():
        return None
    dest_dir = Path(cfg["backup_dir"])
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"nerotech-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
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
