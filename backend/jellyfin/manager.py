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

    def get_library_descendants(self, library_id: str) -> list[sqlite3.Row]:
        connection = self.connect()
        cursor = connection.execute(
            """
            SELECT
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                b.PresentationUniqueKey,
                b.SeriesPresentationUniqueKey
            FROM BaseItems AS b
            JOIN AncestorIds AS a
                ON a.ItemId = b.Id
            WHERE a.ParentItemId = ?
            ORDER BY b.Type, b.Name
            """,
            (library_id,),
        )
        return cursor.fetchall()

    def get_library_items_with_series_context(self, library_id: str) -> list[sqlite3.Row]:
        connection = self.connect()
        cursor = connection.execute(
            """
            SELECT
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                b.PresentationUniqueKey,
                b.SeriesPresentationUniqueKey,
                MAX(
                    CASE
                        WHEN s.Type LIKE '%.Series' THEN s.Id
                        ELSE NULL
                    END
                ) AS SeriesId,
                MAX(
                    CASE
                        WHEN s.Type LIKE '%.Series' THEN s.Name
                        ELSE NULL
                    END
                ) AS SeriesName
            FROM BaseItems AS b
            JOIN AncestorIds AS library_ancestor
                ON library_ancestor.ItemId = b.Id
            LEFT JOIN AncestorIds AS series_ancestor
                ON series_ancestor.ItemId = b.Id
            LEFT JOIN BaseItems AS s
                ON s.Id = series_ancestor.ParentItemId
            WHERE library_ancestor.ParentItemId = ?
            GROUP BY
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                b.PresentationUniqueKey,
                b.SeriesPresentationUniqueKey
            ORDER BY b.Type, b.Name
            """,
            (library_id,),
        )
        return cursor.fetchall()

    def get_items_for_source_paths(self, source_paths: list[Path]) -> list[sqlite3.Row]:
        if not source_paths:
            return []

        connection = self.connect()
        path_filters = " OR ".join("b.Path = ? OR b.Path LIKE ?" for _ in source_paths)
        parameters: list[str] = []
        for path in source_paths:
            resolved = str(path)
            parameters.extend([resolved, f"{resolved}/%"])

        cursor = connection.execute(
            f"""
            SELECT
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                b.PresentationUniqueKey,
                b.SeriesPresentationUniqueKey,
                MAX(
                    CASE
                        WHEN s.Type LIKE '%.Series' THEN s.Id
                        ELSE NULL
                    END
                ) AS SeriesId,
                MAX(
                    CASE
                        WHEN s.Type LIKE '%.Series' THEN s.Name
                        ELSE NULL
                    END
                ) AS SeriesName
            FROM BaseItems AS b
            LEFT JOIN AncestorIds AS series_ancestor
                ON series_ancestor.ItemId = b.Id
            LEFT JOIN BaseItems AS s
                ON s.Id = series_ancestor.ParentItemId
            WHERE b.Path IS NOT NULL
              AND ({path_filters})
            GROUP BY
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                b.PresentationUniqueKey,
                b.SeriesPresentationUniqueKey
            ORDER BY b.Type, b.Name
            """,
            parameters,
        )
        return cursor.fetchall()

    def get_items_by_ids(self, item_ids: list[str]) -> list[sqlite3.Row]:
        if not item_ids:
            return []

        connection = self.connect()
        placeholders = ",".join("?" for _ in item_ids)
        cursor = connection.execute(
            f"""
            SELECT
                b.Id,
                b.Name,
                b.Path,
                b.Type,
                library.Name AS LibraryName
            FROM BaseItems AS b
            LEFT JOIN BaseItems AS library
                ON library.Id = b.TopParentId
                AND library.Type = 'MediaBrowser.Controller.Entities.CollectionFolder'
            WHERE b.Id IN ({placeholders})
            ORDER BY b.Name
            """,
            item_ids,
        )
        return cursor.fetchall()

    def get_baseitems_columns(self) -> set[str]:
        connection = self.connect()
        cursor = connection.execute("PRAGMA table_info(BaseItems)")
        return {row["name"] for row in cursor.fetchall()}

    def find_items_by_normalized_ids(self, item_ids: list[str]) -> list[sqlite3.Row]:
        if not item_ids:
            return []

        columns = self.get_baseitems_columns()
        candidate_columns = [
            column_name
            for column_name in (
                "Id",
                "PresentationUniqueKey",
                "SeriesPresentationUniqueKey",
            )
            if column_name in columns
        ]
        if not candidate_columns:
            return []

        normalized_ids = [item_id.replace("-", "").lower() for item_id in item_ids]
        conditions: list[str] = []
        parameters: list[str] = []
        for column_name in candidate_columns:
            conditions.append(f"REPLACE(LOWER({column_name}), '-', '') IN ({','.join('?' for _ in normalized_ids)})")
            parameters.extend(normalized_ids)

        connection = self.connect()
        cursor = connection.execute(
            f"""
            SELECT
                Id,
                Name,
                Path,
                Type,
                PresentationUniqueKey,
                SeriesPresentationUniqueKey
            FROM BaseItems
            WHERE {' OR '.join(conditions)}
            ORDER BY Name
            """,
            parameters,
        )
        return cursor.fetchall()

    def search_items_by_name_terms(self, search_terms: list[str], limit: int = 20) -> list[sqlite3.Row]:
        cleaned_terms = [term.strip() for term in search_terms if term.strip()]
        if not cleaned_terms:
            return []

        conditions = " OR ".join("Name LIKE ?" for _ in cleaned_terms)
        parameters = [f"%{term}%" for term in cleaned_terms]
        connection = self.connect()
        cursor = connection.execute(
            f"""
            SELECT
                Id,
                Name,
                Path,
                Type,
                TopParentId,
                PresentationUniqueKey,
                SeriesPresentationUniqueKey
            FROM BaseItems
            WHERE {conditions}
            ORDER BY Type, Name
            LIMIT ?
            """,
            [*parameters, limit],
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
