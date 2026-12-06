"""Starts Nerotech for the whole local network: python run_server.py [--open]"""
import os
import socket
import sys
import threading
import time
import webbrowser

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nerotech.settings")
BACKUP_EVERY_HOURS = 6


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def log_to_file():
    """The installed build has no console, so keep a log the support person can read."""
    from core.config import config_dir
    config_dir().mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(config_dir() / "server.log", "a", buffering=1, encoding="utf-8")


def prepare_database():
    """After an update: back up first, then apply any new migrations."""
    from django.core.management import call_command
    from core.backup import make_backup
    from core.config import db_path, load_config

    cfg = load_config()
    if cfg.get("data_dir") and db_path(cfg).exists():
        try:
            make_backup()
        except Exception as exc:
            print("Pre-migration backup failed:", exc)
        call_command("migrate", interactive=False, verbosity=0)


def backup_loop():
    from core.backup import make_backup
    while True:
        time.sleep(BACKUP_EVERY_HOURS * 3600)
        try:
            make_backup()
        except Exception as exc:  # keep the server alive whatever happens
            print("Backup failed:", exc)


def main():
    if getattr(sys, "frozen", False) and sys.stdout is None:
        log_to_file()
    import django
    django.setup()
    from django.core.wsgi import get_wsgi_application
    from waitress import serve

    prepare_database()
    app = get_wsgi_application()
    port = int(os.environ.get("NEROTECH_PORT", "8000"))
    threading.Thread(target=backup_loop, daemon=True).start()
    print(f"Nerotech running\n  This PC : http://localhost:{port}\n  Network : http://{lan_ip()}:{port}", flush=True)
    if "--open" in sys.argv:
        webbrowser.open(f"http://localhost:{port}")
    serve(app, host="0.0.0.0", port=port, threads=8)


if __name__ == "__main__":
    main()
