# -*- mode: python ; coding: utf-8 -*-
# Build with: pyinstaller --noconfirm nerotech.spec   (see build_windows.bat)
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)


def local_modules(package):
    """Every module of our own packages. Django loads many of them by name (INSTALLED_APPS,
    MIDDLEWARE, migrations ...), so PyInstaller cannot discover them by itself."""
    names = {package}
    for f in (ROOT / package).rglob("*.py"):
        parts = list(f.relative_to(ROOT).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        names.add(".".join(parts))
    return sorted(names)


hidden = (collect_submodules("django") + collect_submodules("waitress")
          + local_modules("core") + local_modules("nerotech"))
datas = [("templates", "templates"), ("assets", "assets"), ("core/migrations", "core/migrations")] + collect_data_files("django")

a = Analysis(["run_server.py"], pathex=["."], datas=datas, hiddenimports=hidden, excludes=["tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="nerotech", icon="assets/nerotech.ico",
          console=os.environ.get("NEROTECH_BUILD_CONSOLE") == "1")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="nerotech")
