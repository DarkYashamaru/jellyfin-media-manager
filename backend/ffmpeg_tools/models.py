"""Domain models for ffmpeg-based analysis and planning."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class MediaStream:
    """One stream discovered in a media file."""

    index: int
    stream_type: str
    codec: str
    language: str | None
    description: str
    width: int | None = None
    height: int | None = None
    channels: int | None = None
    sample_rate_hz: int | None = None
    is_attached_picture: bool = False


@dataclass(frozen=True)
class MediaProbeResult:
    """Summarized ffmpeg probe output for one media file."""

    input_path: Path
    container: str | None
    duration_text: str | None
    bitrate_text: str | None
    streams: tuple[MediaStream, ...] = field(default_factory=tuple)
    raw_output: str = ""

    @property
    def video_streams(self) -> list[MediaStream]:
        return [
            stream
            for stream in self.streams
            if stream.stream_type == "video" and not stream.is_attached_picture
        ]

    @property
    def audio_streams(self) -> list[MediaStream]:
        return [stream for stream in self.streams if stream.stream_type == "audio"]

    @property
    def subtitle_streams(self) -> list[MediaStream]:
        return [stream for stream in self.streams if stream.stream_type == "subtitle"]


@dataclass(frozen=True)
class EncodingProfile:
    """A reusable encoding profile for similar source files."""

    name: str
    description: str
    match_rules: dict[str, object]
    video_codecs: tuple[str, ...]
    video_preset: str | None
    video_crf: int
    scale_height: int
    audio_codec: str
    audio_bitrate: str
    copy_subtitles: bool = True


@dataclass(frozen=True)
class StreamPlan:
    """Decision for one stream category in an encoding plan."""

    action: str
    reason: str


@dataclass(frozen=True)
class EncodingPlan:
    """Encoding plan for a specific media file."""

    input_path: Path
    output_path: Path
    profile: EncodingProfile
    selected_video_codec: str
    uses_hardware_encoder: bool
    video_plan: StreamPlan
    audio_plan: StreamPlan
    subtitle_plan: StreamPlan
    output_extension: str
    ffmpeg_args: tuple[str, ...]
