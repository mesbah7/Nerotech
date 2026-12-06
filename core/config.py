"""Machine-level settings (data folder, backup folder) kept outside the database."""
import json
import os
import sys
from pathlib import Path


def config_dir() -> Path:
    override = os.environ.get("NEROTECH_CONFIG_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False) and os.name == "nt":  # installed build runs as a service
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Nerotech"
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "Nerotech"


def config_file() -> Path:
    return config_dir() / "config.json"


def load_config() -> dict:
    try:
        return json.loads(config_file().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def save_config(data: dict) -> None:
    config_dir().mkdir(parents=True, exist_ok=True)
    config_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def db_path(cfg: dict | None = None) -> Path:
    cfg = load_config() if cfg is None else cfg
    if cfg.get("data_dir"):
        return Path(cfg["data_dir"]) / "nerotech.sqlite3"
    return config_dir() / "pending.sqlite3"
