"""Database access helpers for Jellyfin playback reporting data."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from config import load_app_config

DEFAULT_DATABASE_PATH = load_app_config().playback_reporting_db_path


@dataclass(frozen=True)
class PlaybackActivitySummary:
    """Aggregated playback information for one Jellyfin item."""

    item_id: str
    item_name: str | None
    item_type: str | None
    user_count: int
    play_count: int
    total_duration: int
    last_played_at: str


@dataclass(frozen=True)
class PlaybackActivityRow:
    """One playback activity row used for diagnostics."""

    item_id: str
    item_name: str | None
    item_type: str | None
    user_name: str | None
    date_created: str | None


class DatabaseManager:
    """Handle read-only access to the Jellyfin playback reporting database."""

    def __init__(self, database_path: Path | str = DEFAULT_DATABASE_PATH) -> None:
        self.database_path = Path(database_path)
        self.connection: sqlite3.Connection | None = None

    def database_exists(self) -> bool:
        return self.database_path.is_file()

    def connect(self) -> sqlite3.Connection:
        if self.connection is not None:
            return self.connection

        if not self.database_exists():
            raise FileNotFoundError(
                f"Playback reporting database not found: {self.database_path}"
            )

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

    def get_table_columns(self, table_name: str) -> set[str]:
        connection = self.connect()
        cursor = connection.execute(f"PRAGMA table_info({table_name})")
        return {row["name"] for row in cursor.fetchall()}

    def test_connection(self) -> dict[str, object]:
        connection = self.connect()
        sqlite_version = connection.execute("SELECT sqlite_version()").fetchone()[0]
        return {
            "database_path": str(self.database_path),
            "sqlite_version": sqlite_version,
            "tables": self.get_tables(),
        }

    def get_item_activity(self, item_ids: list[str]) -> dict[str, PlaybackActivitySummary]:
        if not item_ids:
            return {}

        connection = self.connect()
        columns = self.get_table_columns("PlaybackActivity")
        placeholders = ",".join("?" for _ in item_ids)
        user_expression = self._resolve_user_count_expression(columns)
        item_name_expression = self._resolve_optional_max_expression(columns, "ItemName")
        item_type_expression = self._resolve_optional_max_expression(columns, "ItemType")
        play_duration_expression = self._resolve_total_duration_expression(columns)
        date_created_expression = self._resolve_last_played_expression(columns)

        cursor = connection.execute(
            f"""
            SELECT
                ItemId,
                {item_name_expression} AS ItemName,
                {item_type_expression} AS ItemType,
                COUNT(*) AS PlayCount,
                {user_expression} AS UserCount,
                {play_duration_expression} AS TotalDuration,
                {date_created_expression} AS LastPlayedAt
            FROM PlaybackActivity
            WHERE ItemId IN ({placeholders})
            GROUP BY ItemId
            ORDER BY LastPlayedAt DESC
            """,
            item_ids,
        )

        return {
            row["ItemId"]: PlaybackActivitySummary(
                item_id=row["ItemId"],
                item_name=row["ItemName"],
                item_type=row["ItemType"],
                user_count=row["UserCount"],
                play_count=row["PlayCount"],
                total_duration=row["TotalDuration"],
                last_played_at=row["LastPlayedAt"],
            )
            for row in cursor.fetchall()
        }

    def get_recent_activity(self, limit: int = 10) -> list[PlaybackActivityRow]:
        connection = self.connect()
        columns = self.get_table_columns("PlaybackActivity")
        item_name_expression = self._resolve_column_reference(columns, "ItemName")
        item_type_expression = self._resolve_column_reference(columns, "ItemType")
        user_expression = self._resolve_first_present_column_reference(
            columns,
            ["UserName", "UserId"],
        )
        date_expression = self._resolve_column_reference(columns, "DateCreated")
        order_expression = "rowid DESC" if "DateCreated" not in columns else "DateCreated DESC"

        cursor = connection.execute(
            f"""
            SELECT
                ItemId,
                {item_name_expression} AS ItemName,
                {item_type_expression} AS ItemType,
                {user_expression} AS UserName,
                {date_expression} AS DateCreated
            FROM PlaybackActivity
            ORDER BY {order_expression}
            LIMIT ?
            """,
            (limit,),
        )

        return [
            PlaybackActivityRow(
                item_id=row["ItemId"],
                item_name=row["ItemName"],
                item_type=row["ItemType"],
                user_name=row["UserName"],
                date_created=row["DateCreated"],
            )
            for row in cursor.fetchall()
        ]

    def _resolve_user_count_expression(self, columns: set[str]) -> str:
        if "UserName" in columns:
            return "COUNT(DISTINCT UserName)"
        if "UserId" in columns:
            return "COUNT(DISTINCT UserId)"
        return "0"

    def _resolve_optional_max_expression(
        self,
        columns: set[str],
        column_name: str,
    ) -> str:
        if column_name in columns:
            return f"MAX({column_name})"
        return "NULL"

    def _resolve_total_duration_expression(self, columns: set[str]) -> str:
        if "PlayDuration" in columns:
            return "COALESCE(SUM(PlayDuration), 0)"
        return "0"

    def _resolve_last_played_expression(self, columns: set[str]) -> str:
        if "DateCreated" in columns:
            return "MAX(DateCreated)"
        return "NULL"

    def _resolve_column_reference(self, columns: set[str], column_name: str) -> str:
        if column_name in columns:
            return column_name
        return "NULL"

    def _resolve_first_present_column_reference(
        self,
        columns: set[str],
        column_names: list[str],
    ) -> str:
        for column_name in column_names:
            if column_name in columns:
                return column_name
        return "NULL"

    def __enter__(self) -> "DatabaseManager":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
