"""Result models for media usage analysis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from jellyfin import JellyfinLibraryKind


@dataclass(frozen=True)
class UnplayedTitle:
    """A top-level movie or show with no playback matches."""

    library_name: str
    library_kind: JellyfinLibraryKind
    title_name: str
    title_path: Path | None
    size_bytes: int
