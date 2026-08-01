"""Derive reusable profile suggestions and stream-layout identities."""

from __future__ import annotations

from dataclasses import dataclass

from ffmpeg_tools.models import EncodingProfile, MediaProbeResult, MediaStream

DEFAULT_TARGET_VIDEO_CODECS = (
    "av1_qsv",
    "av1_vaapi",
    "libsvtav1",
    "librav1e",
    "libaom-av1",
)


@dataclass(frozen=True)
class ProfileSuggestion:
    """Backend-generated default profile settings for one stream layout."""

    stream_layout_signature: str
    stream_layout_label: str
    name: str
    description: str
    containers: tuple[str, ...]
    source_video_codecs: tuple[str, ...]
    min_video_height: int | None
    max_video_height: int | None
    path_terms: tuple[str, ...]
    target_video_codecs: tuple[str, ...]
    video_preset: str | None
    video_crf: int
    scale_height: int
    audio_codec: str
    audio_bitrate: str
    copy_subtitles: bool

    def to_profile(
        self,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> EncodingProfile:
        return EncodingProfile(
            name=name or self.name,
            description=description or self.description,
            match_rules={
                "stream_layout_signature": self.stream_layout_signature,
                "containers": list(self.containers),
                "video_codecs": list(self.source_video_codecs),
                "min_video_height": self.min_video_height,
                "max_video_height": self.max_video_height,
                "path_terms": list(self.path_terms),
            },
            video_codecs=self.target_video_codecs,
            video_preset=self.video_preset,
            video_crf=self.video_crf,
            scale_height=self.scale_height,
            audio_codec=self.audio_codec,
            audio_bitrate=self.audio_bitrate,
            copy_subtitles=self.copy_subtitles,
        )


class ReencodeProfileValidator:
    """Generate exact layout identities and default profiles from real streams."""

    def relevant_streams(self, probe_result: MediaProbeResult) -> list[MediaStream]:
        streams: list[MediaStream] = []
        for stream in probe_result.streams:
            if stream.stream_type == "video" and stream.is_attached_picture:
                continue
            if stream.stream_type not in {"video", "audio", "subtitle"}:
                continue
            streams.append(stream)
        return streams

    def build_stream_layout_signature(self, probe_result: MediaProbeResult) -> str:
        parts: list[str] = []
        for stream in self.relevant_streams(probe_result):
            if stream.stream_type == "video":
                width = stream.width or 0
                height = stream.height or 0
                parts.append(f"video:{stream.codec}:{width}x{height}")
                continue

            if stream.stream_type == "audio":
                channels = stream.channels or 0
                sample_rate_hz = stream.sample_rate_hz or 0
                parts.append(f"audio:{stream.codec}:{channels}:{sample_rate_hz}")
                continue

            language = stream.language or ""
            parts.append(f"subtitle:{stream.codec}:{language}")

        return "|".join(parts)

    def build_stream_layout_label(self, probe_result: MediaProbeResult) -> str:
        labels: list[str] = []
        for stream in self.relevant_streams(probe_result):
            if stream.stream_type == "video":
                if stream.height:
                    labels.append(f"video:{stream.codec} {stream.height}p")
                else:
                    labels.append(f"video:{stream.codec}")
                continue

            if stream.stream_type == "audio":
                if stream.channels:
                    labels.append(f"audio:{stream.codec} {stream.channels}ch")
                else:
                    labels.append(f"audio:{stream.codec}")
                continue

            if stream.language:
                labels.append(f"subtitle:{stream.codec} {stream.language}")
            else:
                labels.append(f"subtitle:{stream.codec}")

        return " | ".join(labels)

    def build_profile_suggestion(self, probe_result: MediaProbeResult) -> ProfileSuggestion:
        video_streams = [
            stream for stream in self.relevant_streams(probe_result) if stream.stream_type == "video"
        ]
        if not video_streams:
            raise ValueError("Cannot build a profile suggestion without a primary video stream.")

        primary_video = video_streams[0]
        signature = self.build_stream_layout_signature(probe_result)
        label = self.build_stream_layout_label(probe_result)
        container = probe_result.container or ""
        target_height = min(primary_video.height or 720, 720)
        name = self._build_profile_name(label, signature)

        return ProfileSuggestion(
            stream_layout_signature=signature,
            stream_layout_label=label,
            name=name,
            description=f"Profile for layout {label}",
            containers=(container,) if container else tuple(),
            source_video_codecs=(primary_video.codec,),
            min_video_height=primary_video.height,
            max_video_height=primary_video.height,
            path_terms=tuple(),
            target_video_codecs=DEFAULT_TARGET_VIDEO_CODECS,
            video_preset="6",
            video_crf=28,
            scale_height=target_height,
            audio_codec="libopus",
            audio_bitrate="128k",
            copy_subtitles=True,
        )

    def _build_profile_name(self, label: str, signature: str) -> str:
        slug = (
            label.replace(" | ", "-")
            .replace(":", "-")
            .replace("/", "-")
            .replace(" ", "-")
            .replace(".", "-")
            .lower()
        )
        return f"layout-{slug}-{self._hash_signature(signature)}"

    def _hash_signature(self, signature: str) -> str:
        value = 0
        for character in signature:
            value = (value * 31 + ord(character)) & 0xFFFFFFFF
        return f"{value:08x}"
