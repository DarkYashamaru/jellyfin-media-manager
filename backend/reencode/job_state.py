"""Shared mutable state object for background re-encode jobs."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import ReencodeFileExecutionResult


@dataclass
class ReencodeJobState:
    """Mutable job state tracked while a title is encoding."""

    job_id: str
    title_id: str
    title_name: str
    library_name: str
    output_root: str
    profile_name: str
    status: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    total_files: int = 0
    completed_files: int = 0
    current_file: str | None = None
    current_output_path: str | None = None
    last_output_line: str | None = None
    error_message: str | None = None
    results: list[ReencodeFileExecutionResult] = field(default_factory=list)
