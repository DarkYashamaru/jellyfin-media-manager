"""Domain models for the re-encode workflow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ffmpeg_tools.models import EncodingPlan, MediaProbeResult
from jellyfin import JellyfinLibraryKind, JellyfinTitle
@dataclass(frozen=True)
class ReencodeTitle:
    """A movie or show candidate for re-encoding."""

    library_id: str
    library_name: str
    library_kind: JellyfinLibraryKind
    item_id: str
    name: str
    path: Path | None
    size_bytes: int
    is_unwatched: bool


@dataclass(frozen=True)
class ReencodeVideoFile:
    """One video file under a selected title."""

    input_path: Path
    relative_path: Path
    probe_result: MediaProbeResult
    stream_layout_signature: str
    stream_layout_label: str


@dataclass(frozen=True)
class ReencodeProfileOption:
    """One selectable predefined profile."""

    name: str
    description: str
    scale_height: int
    video_crf: int
    audio_codec: str
    audio_bitrate: str
    copy_subtitles: bool


@dataclass(frozen=True)
class ReencodeStreamLayoutGroup:
    """A group of files that share the exact same stream layout."""

    signature: str
    label: str
    video_files: tuple[ReencodeVideoFile, ...]


@dataclass(frozen=True)
class ReencodeInspection:
    """Inspection details for a title and its video files."""

    title: ReencodeTitle
    video_files: tuple[ReencodeVideoFile, ...]
    layout_groups: tuple[ReencodeStreamLayoutGroup, ...] = tuple()
    available_profiles: tuple[ReencodeProfileOption, ...] = tuple()


@dataclass(frozen=True)
class ReencodePlanPreview:
    """Planned encoding commands for a selected title."""

    title: ReencodeTitle
    output_root: Path
    plans: tuple[EncodingPlan, ...]


@dataclass(frozen=True)
class ReencodeFileExecutionResult:
    """Execution result for one file."""

    input_path: Path
    output_path: Path
    profile_name: str
    status: str
    return_code: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class ReencodeTitleExecutionResult:
    """Execution result for a title-level re-encode request."""

    title: JellyfinTitle
    output_root: Path
    results: tuple[ReencodeFileExecutionResult, ...]
