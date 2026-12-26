from django.db import connection
from django.db.backends.signals import connection_created
from django.dispatch import receiver


@receiver(connection_created)
def configure_sqlite(sender, connection, **kwargs):
    """Enable foreign keys and WAL mode on SQLite connections."""
    if connection.vendor == "sqlite":
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=10000;")


def q(sql: str, params=()):
    """Execute a SELECT and return all rows as dictionaries."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def one(sql: str, params=()):
    """Execute a SELECT and return the first row as a dict (or None)."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()
        if row is None:
            return None
        columns = [col[0] for col in cursor.description]
        return dict(zip(columns, row))


def run(sql: str, params=()) -> int:
    """Execute INSERT/UPDATE/DELETE using Django's managed connection."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount