"""Domain models for Jellyfin libraries."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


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
