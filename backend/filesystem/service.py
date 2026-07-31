"""Filesystem size helpers for media paths."""

from __future__ import annotations

from pathlib import Path


class FileSystemService:
    """Read-only filesystem operations used by analysis code."""

    def get_path_size(self, path: Path | str | None) -> int:
        if path is None:
            return 0

        resolved_path = Path(path)
        if not resolved_path.exists():
            return 0

        if resolved_path.is_file():
            return resolved_path.stat().st_size

        total_size = 0
        for child_path in resolved_path.rglob("*"):
            if not child_path.is_file():
                continue
            try:
                total_size += child_path.stat().st_size
            except OSError:
                continue

        return total_size
