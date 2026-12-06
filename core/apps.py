from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _sqlite_pragmas(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        cur = connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA synchronous=NORMAL;")


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "نيروتك"

    def ready(self):
        connection_created.connect(_sqlite_pragmas)
