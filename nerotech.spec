# -*- mode: python ; coding: utf-8 -*-
# Build with: pyinstaller --noconfirm nerotech.spec   (see build_windows.bat)
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = (collect_submodules("django") + collect_submodules("core")
          + collect_submodules("nerotech") + collect_submodules("waitress"))
datas = [("templates", "templates"), ("assets", "assets"), ("core/migrations", "core/migrations")] + collect_data_files("django")

a = Analysis(["run_server.py"], pathex=["."], datas=datas, hiddenimports=hidden, excludes=["tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="nerotech", icon="assets/nerotech.ico",
          console=os.environ.get("NEROTECH_BUILD_CONSOLE") == "1")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="nerotech")
