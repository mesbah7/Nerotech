"""Starts Nerotech for the whole local network: python run_server.py [--open]

Installed build extras:  --wait-open  waits until the server answers, then opens the browser.
"""
import os
import socket
import sys
import threading
import time
import traceback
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


def headless():
    """True for the installed build started by the scheduler (no console to print to)."""
    if not getattr(sys, "frozen", False):
        return False
    out = sys.stdout
    return out is None or not hasattr(out, "isatty") or not out.isatty()


def log_to_file():
    """Keep a log the support person can read: C:\\ProgramData\\Nerotech\\server.log"""
    from core.config import config_dir
    config_dir().mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(config_dir() / "server.log", "a", buffering=1, encoding="utf-8")
    print(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} starting ===", flush=True)


def wait_for_port(port, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return True
        except OSError:
            time.sleep(1)
    return False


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


def run():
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


def say(message):
    print(message, flush=True)
    if os.name == "nt" and getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, "Nerotech", 0x40)


def reset_password_cli():
    """nerotech.exe --reset-password <username> <new password>   (run on the server PC)"""
    i = sys.argv.index("--reset-password")
    if len(sys.argv) < i + 3:
        say("الاستخدام: nerotech.exe --reset-password <اسم المستخدم> <كلمة المرور الجديدة>")
        return
    username, new_password = sys.argv[i + 1], sys.argv[i + 2]
    import django
    django.setup()
    from django.contrib.auth import get_user_model
    from core.account import issue_code

    prepare_database()
    user = get_user_model().objects.filter(username__iexact=username).first()
    if user is None:
        say(f"المستخدم {username} غير موجود.")
        return
    user.set_password(new_password)
    user.is_active = True
    user.save()
    say(f"تم تغيير كلمة المرور للمستخدم {user.username}.\nرمز الاسترجاع الجديد: {issue_code(user)}")


def main():
    port = int(os.environ.get("NEROTECH_PORT", "8000"))
    if "--wait-open" in sys.argv:  # used by the installer's "open now" step
        wait_for_port(port)
        webbrowser.open(f"http://localhost:{port}")
        return
    if headless():
        log_to_file()
    if "--reset-password" in sys.argv:
        reset_password_cli()
        return
    try:
        run()
    except Exception:
        print("STARTUP FAILED:\n" + traceback.format_exc(), flush=True)
        raise


if __name__ == "__main__":
    main()
