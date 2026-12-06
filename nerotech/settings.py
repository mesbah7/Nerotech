import os
import sys
from pathlib import Path

from core.config import db_path, load_config, save_config

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))

_cfg = load_config()
if "secret_key" not in _cfg:
    from django.core.management.utils import get_random_secret_key
    _cfg["secret_key"] = get_random_secret_key()
    save_config(_cfg)

SECRET_KEY = _cfg["secret_key"]
DEBUG = os.environ.get("NEROTECH_DEBUG") == "1"
ALLOWED_HOSTS = ["*"]  # local network only

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "core.apps.CoreConfig",
]

MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "core.middleware.SetupRequiredMiddleware",
]

ROOT_URLCONF = "nerotech.urls"
WSGI_APPLICATION = "nerotech.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

# The database file lives where the user chose during first-run setup.
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": str(db_path(_cfg)),
    "OPTIONS": {"timeout": 20},
}}

# Signed cookies keep sessions independent of the database location.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_AGE = 60 * 60 * 10

AUTH_PASSWORD_VALIDATORS = []
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LANGUAGE_CODE = "ar"
TIME_ZONE = "Africa/Cairo"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
