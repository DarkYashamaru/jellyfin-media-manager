"""Profile loading and matching for ffmpeg encoding plans."""

from __future__ import annotations

import json
from pathlib import Path

from reencode.profile_validator import ReencodeProfileValidator

from .models import EncodingProfile, MediaProbeResult


class ProfileRegistry:
    """Load encoding profiles and select the first compatible one."""

    def __init__(self, profiles_path: Path | str) -> None:
        self.profiles_path = Path(profiles_path)
        self.profile_validator = ReencodeProfileValidator()

    def load_profiles(self) -> list[EncodingProfile]:
        data = json.loads(self.profiles_path.read_text(encoding="utf-8"))
        profiles: list[EncodingProfile] = []
        for item in data["profiles"]:
            profiles.append(
                EncodingProfile(
                    name=item["name"],
                    description=item["description"],
                    match_rules=item["match_rules"],
                    video_codecs=tuple(item["video_codecs"]),
                    video_preset=item.get("video_preset"),
                    video_crf=int(item["video_crf"]),
                    scale_height=int(item["scale_height"]),
                    audio_codec=item["audio_codec"],
                    audio_bitrate=item["audio_bitrate"],
                    copy_subtitles=bool(item.get("copy_subtitles", True)),
                )
            )
        return profiles

    def add_profile(self, profile: EncodingProfile) -> None:
        data = json.loads(self.profiles_path.read_text(encoding="utf-8"))
        profiles = data.setdefault("profiles", [])
        profiles.append(
            {
                "name": profile.name,
                "description": profile.description,
                "match_rules": profile.match_rules,
                "video_codecs": list(profile.video_codecs),
                "video_preset": profile.video_preset,
                "video_crf": profile.video_crf,
                "scale_height": profile.scale_height,
                "audio_codec": profile.audio_codec,
                "audio_bitrate": profile.audio_bitrate,
                "copy_subtitles": profile.copy_subtitles,
            }
        )
        self.profiles_path.write_text(
            json.dumps(data, indent=2) + "\n",
            encoding="utf-8",
        )

    def match_profile(self, probe_result: MediaProbeResult) -> EncodingProfile | None:
        for profile in self.load_profiles():
            if self._matches(profile, probe_result):
                return profile
        return None

    def get_profile(self, profile_name: str) -> EncodingProfile | None:
        for profile in self.load_profiles():
            if profile.name == profile_name:
                return profile
        return None

    def _matches(
        self,
        profile: EncodingProfile,
        probe_result: MediaProbeResult,
    ) -> bool:
        rules = profile.match_rules
        if not probe_result.video_streams:
            return False

        expected_stream_layout = rules.get("stream_layout_signature")
        if expected_stream_layout:
            return self.profile_validator.build_stream_layout_signature(probe_result) == str(
                expected_stream_layout
            )

        primary_video = probe_result.video_streams[0]
        min_height = rules.get("min_video_height")
        max_height = rules.get("max_video_height")
        allowed_video_codecs = rules.get("video_codecs", [])
        allowed_containers = rules.get("containers", [])
        path_terms = rules.get("path_terms", [])

        if min_height is not None and (primary_video.height or 0) < int(min_height):
            return False
        if max_height is not None and (primary_video.height or 0) > int(max_height):
            return False
        if allowed_video_codecs and primary_video.codec not in allowed_video_codecs:
            return False
        if allowed_containers and probe_result.container not in allowed_containers:
            return False

        normalized_path = str(probe_result.input_path).casefold()
        for term in path_terms:
            if str(term).casefold() not in normalized_path:
                return False

        return True
