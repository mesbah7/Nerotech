import secrets

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid misreading
MAX_FAILS = 5
LOCK_MINUTES = 15


def new_code():
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def normalize(code):
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())
