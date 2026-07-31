"""Reusable show-level transcoding workflow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from .executor import FFmpegExecutionService
from .planner import EncoderPlanner
from .probe import FFmpegProbeService
from .profiles import ProfileRegistry

VIDEO_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".m4v",
    ".avi",
    ".mov",
    ".ts",
    ".m2ts",
    ".wmv",
}


@dataclass(frozen=True)
class TranscodeJobResult:
    """Outcome for one transcoded video file."""

    input_path: Path
    output_path: Path
    profile_name: str
    return_code: int


class ShowTranscodeService:
    """Probe, plan, and transcode all video files under one show root."""

    def __init__(
        self,
        probe_service: FFmpegProbeService,
        planner: EncoderPlanner,
        execution_service: FFmpegExecutionService,
        profile_registry: ProfileRegistry,
    ) -> None:
        self.probe_service = probe_service
        self.planner = planner
        self.execution_service = execution_service
        self.profile_registry = profile_registry

    def collect_video_files(self, show_root: Path | str) -> list[Path]:
        resolved_root = Path(show_root)
        files = [
            path
            for path in resolved_root.rglob("*")
            if path.is_file() and path.suffix.casefold() in VIDEO_EXTENSIONS
        ]
        return sorted(files)

    def transcode_show(
        self,
        show_root: Path | str,
        output_root: Path | str,
        log_stream: TextIO,
    ) -> list[TranscodeJobResult]:
        resolved_show_root = Path(show_root)
        resolved_output_root = Path(output_root)
        available_video_encoders = self.probe_service.list_encoders()
        results: list[TranscodeJobResult] = []

        for input_path in self.collect_video_files(resolved_show_root):
            relative_path = input_path.relative_to(resolved_show_root)
            output_path = self._build_output_path(
                resolved_output_root,
                resolved_show_root.name,
                relative_path,
            )

            log_stream.write(f"\n=== {input_path} ===\n")
            log_stream.flush()

            probe_result = self.probe_service.probe(input_path)
            profile = self.profile_registry.match_profile(probe_result)
            if profile is None:
                raise RuntimeError(f"No encoding profile matched file: {input_path}")

            plan = self.planner.build_plan(
                probe_result,
                profile,
                available_video_encoders=available_video_encoders,
                output_path=output_path,
                sample_duration_seconds=None,
            )

            log_stream.write(
                f"Profile: {profile.name} | Encoder: {plan.selected_video_codec} | "
                f"Output: {plan.output_path}\n"
            )
            log_stream.flush()

            return_code = self.execution_service.run_with_live_output(plan, log_stream)
            results.append(
                TranscodeJobResult(
                    input_path=input_path,
                    output_path=plan.output_path,
                    profile_name=profile.name,
                    return_code=return_code,
                )
            )

            if return_code != 0:
                raise RuntimeError(f"Transcode failed for file: {input_path}")

        return results

    def _build_output_path(
        self,
        output_root: Path,
        show_name: str,
        relative_path: Path,
    ) -> Path:
        output_directory = output_root / show_name / relative_path.parent
        return output_directory / f"{relative_path.stem}.av1-720p.mkv"
