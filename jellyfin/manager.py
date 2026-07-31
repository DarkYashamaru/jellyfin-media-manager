"""Read-only access to Jellyfin's main metadata database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config import load_app_config

DEFAULT_JELLYFIN_DB_PATH = load_app_config().jellyfin_db_path


class JellyfinManager:
    """Handle read-only access to jellyfin.db."""

    def __init__(self, database_path: Path | str = DEFAULT_JELLYFIN_DB_PATH) -> None:
        self.database_path = Path(database_path)
        self.connection: sqlite3.Connection | None = None

    def database_exists(self) -> bool:
        return self.database_path.is_file()

    def connect(self) -> sqlite3.Connection:
        if self.connection is not None:
            return self.connection

        if not self.database_exists():
            raise FileNotFoundError(f"Jellyfin metadata database not found: {self.database_path}")

        self.connection = sqlite3.connect(
            f"file:{self.database_path}?mode=ro",
            uri=True,
        )
        self.connection.row_factory = sqlite3.Row
        return self.connection

    def close(self) -> None:
        if self.connection is None:
            return

        self.connection.close()
        self.connection = None

    def get_tables(self) -> list[str]:
        connection = self.connect()
        cursor = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
            """
        )
        return [row["name"] for row in cursor.fetchall()]

    def get_collection_folders(self) -> list[sqlite3.Row]:
        connection = self.connect()
        cursor = connection.execute(
            """
            SELECT
                Id,
                Name,
                Path,
                ParentId,
                TopParentId
            FROM BaseItems
            WHERE Type = 'MediaBrowser.Controller.Entities.CollectionFolder'
            ORDER BY Name
            """
        )
        return cursor.fetchall()

    def test_connection(self) -> dict[str, object]:
        connection = self.connect()
        sqlite_version = connection.execute("SELECT sqlite_version()").fetchone()[0]
        return {
            "database_path": str(self.database_path),
            "sqlite_version": sqlite_version,
            "tables": self.get_tables(),
        }

    def __enter__(self) -> "JellyfinManager":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
