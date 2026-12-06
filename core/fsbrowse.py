"""Folder listing for the in-browser folder picker (the browser cannot reveal real paths)."""
import os
import string
from pathlib import Path

HIDDEN = {"$recycle.bin", "system volume information", "windows", "programdata", "$windows.~bt"}


def roots():
    if os.name == "nt":
        return [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    return ["/", str(Path.home())]


def list_dirs(raw):
    """-> {"path", "parent", "dirs": [{"name", "path"}]}; raises OSError if it cannot be read."""
    if not raw:
        return {"path": "", "parent": None, "dirs": [{"name": r, "path": r} for r in roots()]}
    p = Path(raw)
    if not p.is_dir():
        raise NotADirectoryError(raw)
    dirs = []
    with os.scandir(p) as it:
        for entry in it:
            try:
                if entry.is_dir() and not entry.name.startswith(".") and entry.name.lower() not in HIDDEN:
                    dirs.append({"name": entry.name, "path": str(Path(entry.path))})
            except OSError:
                continue
    dirs.sort(key=lambda d: d["name"].lower())
    parent = "" if p.parent == p else str(p.parent)
    return {"path": str(p), "parent": parent, "dirs": dirs}


def make_dir(parent, name):
    name = (name or "").strip()
    if not name or name in (".", "..") or any(c in name for c in '\\/:*?"<>|'):
        raise ValueError("اسم المجلد غير صالح.")
    target = Path(parent) / name
    target.mkdir(exist_ok=True)
    return str(target)
