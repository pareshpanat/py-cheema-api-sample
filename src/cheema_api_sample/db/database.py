"""One SQLite database for the app, with versioned migrations run at startup.

``app.add_database(database)`` opens it at startup and closes it at shutdown, and handlers get one
pooled connection per request through ``use_database()``. The migrations in ``db/migrations`` run
once each, in order, as the app starts (``cheema migrate status`` lists them).

Swap ``SQLiteDatabase`` for ``PostgresDatabase(url)`` (``pip install "py-cheema-api[postgres]"``)
when you outgrow one file; the connection helpers are the same, only the placeholders change
(``$1`` instead of ``?``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from cheema import SQLiteConnection, SQLiteDatabase, use_database

from cheema_api_sample.core.app_config import database_settings

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
DATABASE_PATH = Path(database_settings.path)


def ensure_database_folder() -> None:
    if str(DATABASE_PATH) != ":memory:":
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)


ensure_database_folder()


def sibling_file(suffix: str) -> str:
    """A file beside the database (``data/sample-jobs.db``) for the job store, locks and audit log."""
    if str(DATABASE_PATH) == ":memory:":
        return f"sample{suffix}"
    return str(DATABASE_PATH.with_name(DATABASE_PATH.stem + suffix))


# begin="BEGIN IMMEDIATE" takes the write lock when a transaction starts, which avoids
# "database is locked" when several requests write at once.
database = SQLiteDatabase(str(DATABASE_PATH), begin="BEGIN IMMEDIATE")

# Reusable aliases: `conn: Conn` for reads, `conn: Tx` for work that commits or rolls back as a whole.
Conn = Annotated[SQLiteConnection, use_database()]
Tx = Annotated[SQLiteConnection, use_database(transaction=True)]
