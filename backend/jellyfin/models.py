"""Domain models for Jellyfin libraries."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class JellyfinLibraryKind(StrEnum):
    """High-level library kinds relevant for cleanup analysis."""

    MOVIES = "movies"
    SERIES = "series"
    OTHER = "other"


@dataclass(frozen=True)
class JellyfinLibrary:
    """Represents one Jellyfin collection folder and its backing paths."""

    id: str
    name: str
    virtual_path: Path
    collection_type: str | None
    parent_id: str | None
    top_parent_id: str | None
    source_paths: tuple[Path, ...] = field(default_factory=tuple)
    options_path: Path | None = None

    @property
    def missing_source_paths(self) -> list[Path]:
        return [path for path in self.source_paths if not path.exists()]

    @property
    def kind(self) -> JellyfinLibraryKind:
        normalized_type = (self.collection_type or "").casefold()
        if normalized_type in {"movies", "homevideos"}:
            return JellyfinLibraryKind.MOVIES
        if normalized_type in {"tvshows", "series"}:
            return JellyfinLibraryKind.SERIES
        return JellyfinLibraryKind.OTHER


@dataclass(frozen=True)
class JellyfinItem:
    """Represents a Jellyfin item resolved from the metadata database."""

    id: str
    name: str
    item_type: str
    path: Path | None
    presentation_unique_key: str | None = None
    series_presentation_unique_key: str | None = None
    series_id: str | None = None
    series_name: str | None = None


@dataclass(frozen=True)
class JellyfinTitle:
    """A top-level movie or show candidate for cleanup analysis."""

    library_id: str
    library_name: str
    library_kind: JellyfinLibraryKind
    item_id: str
    name: str
    path: Path | None
