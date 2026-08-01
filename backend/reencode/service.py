"""Orchestration for the re-encode workflow."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from analysis import MediaAnalysisService
from ffmpeg_tools import (
    EncoderPlanner,
    FFmpegExecutionService,
    FFmpegProbeService,
    ProfileRegistry,
    ShowTranscodeService,
)
from filesystem import FileSystemService
from jellyfin import JellyfinLibraryKind, JellyfinLibraryService, JellyfinTitle
from utils import logger

from .models import (
    ReencodeFileExecutionResult,
    ReencodeInspection,
    ReencodeProfileOption,
    ReencodePlanPreview,
    ReencodeStreamLayoutGroup,
    ReencodeTitle,
    ReencodeTitleExecutionResult,
    ReencodeVideoFile,
)
from .profile_validator import ReencodeProfileValidator


class ReencodeService:
    """High-level API for selecting, inspecting, planning, and encoding titles."""

    def __init__(
        self,
        library_service: JellyfinLibraryService,
        analysis_service: MediaAnalysisService,
        filesystem_service: FileSystemService,
        profile_registry: ProfileRegistry,
        probe_service: FFmpegProbeService,
        planner: EncoderPlanner,
        execution_service: FFmpegExecutionService,
        transcoder: ShowTranscodeService,
        profile_validator: ReencodeProfileValidator,
    ) -> None:
        self.library_service = library_service
        self.analysis_service = analysis_service
        self.filesystem_service = filesystem_service
        self.profile_registry = profile_registry
        self.probe_service = probe_service
        self.planner = planner
        self.execution_service = execution_service
        self.transcoder = transcoder
        self.profile_validator = profile_validator

    def list_libraries(self) -> list[tuple[str, str, str]]:
        libraries = self.library_service.list_libraries()
        return [
            (library.id, library.name, library.kind.value)
            for library in libraries
            if library.kind is not JellyfinLibraryKind.OTHER
        ]

    def list_titles(
        self,
        library_name: str,
        scope: str,
        limit: int,
    ) -> list[ReencodeTitle]:
        library = self.library_service.get_library_by_name(library_name)
        if library is None:
            raise ValueError(f"Library not found: {library_name}")

        if library.kind is JellyfinLibraryKind.OTHER:
            return []

        all_titles = self.library_service.list_library_titles(library.name)
        size_by_id = {
            title.item_id: self.filesystem_service.get_path_size(title.path)
            for title in all_titles
        }

        if scope == "all":
            results = [
                ReencodeTitle(
                    library_id=title.library_id,
                    library_name=title.library_name,
                    library_kind=title.library_kind,
                    item_id=title.item_id,
                    name=title.name,
                    path=title.path,
                    size_bytes=size_by_id[title.item_id],
                    is_unwatched=False,
                )
                for title in all_titles
            ]
        elif scope == "unwatched":
            unwatched = self.analysis_service.get_unplayed_titles_for_library(library.name)
            unwatched_lookup = {
                (title.title_name, str(title.title_path) if title.title_path else None): title
                for title in unwatched
            }
            results = []
            for title in all_titles:
                key = (title.name, str(title.path) if title.path else None)
                unwatched_title = unwatched_lookup.get(key)
                if unwatched_title is None:
                    continue
                results.append(
                    ReencodeTitle(
                        library_id=title.library_id,
                        library_name=title.library_name,
                        library_kind=title.library_kind,
                        item_id=title.item_id,
                        name=title.name,
                        path=title.path,
                        size_bytes=unwatched_title.size_bytes,
                        is_unwatched=True,
                    )
                )
        else:
            raise ValueError(f"Unsupported scope: {scope}")

        return sorted(results, key=lambda title: title.size_bytes, reverse=True)[:limit]

    def get_title_by_id(self, title_id: str) -> ReencodeTitle:
        for library in self.library_service.list_libraries():
            if library.kind is JellyfinLibraryKind.OTHER:
                continue

            for title in self.library_service.list_library_titles(library.name):
                if title.item_id != title_id:
                    continue

                unwatched_item_ids = {
                    (candidate.title_name, str(candidate.title_path) if candidate.title_path else None)
                    for candidate in self.analysis_service.get_unplayed_titles_for_library(
                        library.name
                    )
                }
                title_key = (title.name, str(title.path) if title.path else None)
                return ReencodeTitle(
                    library_id=title.library_id,
                    library_name=title.library_name,
                    library_kind=title.library_kind,
                    item_id=title.item_id,
                    name=title.name,
                    path=title.path,
                    size_bytes=self.filesystem_service.get_path_size(title.path),
                    is_unwatched=title_key in unwatched_item_ids,
                )

        raise ValueError(f"Title not found: {title_id}")

    def inspect_title(self, title_id: str) -> ReencodeInspection:
        title = self.get_title_by_id(title_id)
        if title.path is None:
            return ReencodeInspection(title=title, video_files=tuple())

        video_files = []
        for input_path in self.transcoder.collect_video_files(title.path):
            probe_result = self.probe_service.probe(input_path)
            signature = self.profile_validator.build_stream_layout_signature(probe_result)
            label = self.profile_validator.build_stream_layout_label(probe_result)
            video_files.append(
                ReencodeVideoFile(
                    input_path=input_path,
                    relative_path=input_path.relative_to(title.path),
                    probe_result=probe_result,
                    stream_layout_signature=signature,
                    stream_layout_label=label,
                )
            )

        groups_by_signature: dict[str, list[ReencodeVideoFile]] = defaultdict(list)
        for video_file in video_files:
            groups_by_signature[video_file.stream_layout_signature].append(video_file)

        layout_groups = tuple(
            ReencodeStreamLayoutGroup(
                signature=signature,
                label=grouped_files[0].stream_layout_label,
                video_files=tuple(grouped_files),
            )
            for signature, grouped_files in sorted(
                groups_by_signature.items(),
                key=lambda item: item[0],
            )
        )

        available_profiles = tuple(
            ReencodeProfileOption(
                name=profile.name,
                description=profile.description,
                scale_height=profile.scale_height,
                video_crf=profile.video_crf,
                audio_codec=profile.audio_codec,
                audio_bitrate=profile.audio_bitrate,
                copy_subtitles=profile.copy_subtitles,
            )
            for profile in self.profile_registry.load_profiles()
        )

        return ReencodeInspection(
            title=title,
            video_files=tuple(video_files),
            layout_groups=layout_groups,
            available_profiles=available_profiles,
        )

    def build_plan_preview(
        self,
        title_id: str,
        output_root: Path | str,
        profile_name: str,
    ) -> ReencodePlanPreview:
        inspection = self.inspect_title(title_id)
        if not inspection.video_files:
            raise ValueError("No video files were found for this title.")

        profile = self.profile_registry.get_profile(profile_name)
        if profile is None:
            raise ValueError(f"Profile not found: {profile_name}")

        available_video_encoders = self.probe_service.list_encoders()
        resolved_output_root = Path(output_root)
        plans = []
        assert inspection.title.path is not None
        logger.info(
            "Building re-encode plan title_id=%s title_name=%s profile=%s output_root=%s available_encoders=%s file_count=%s",
            inspection.title.item_id,
            inspection.title.name,
            profile.name,
            resolved_output_root,
            ",".join(sorted(available_video_encoders)),
            len(inspection.video_files),
        )
        for video_file in inspection.video_files:
            output_path = self._build_output_path(
                output_root=resolved_output_root,
                title=inspection.title,
                relative_path=video_file.relative_path,
                scale_height=profile.scale_height,
            )
            plan = self.planner.build_plan(
                video_file.probe_result,
                profile,
                available_video_encoders=available_video_encoders,
                output_path=output_path,
            )
            logger.info(
                "Planned file input=%s output=%s codec=%s hardware=%s video_action=%s audio_action=%s subtitle_action=%s",
                plan.input_path,
                plan.output_path,
                plan.selected_video_codec,
                plan.uses_hardware_encoder,
                plan.video_plan.action,
                plan.audio_plan.action,
                plan.subtitle_plan.action,
            )
            plans.append(plan)

        return ReencodePlanPreview(
            title=inspection.title,
            output_root=resolved_output_root,
            plans=tuple(plans),
        )

    def execute_title(
        self,
        title_id: str,
        output_root: Path | str,
        profile_name: str,
    ) -> ReencodeTitleExecutionResult:
        preview = self.build_plan_preview(title_id, output_root, profile_name)
        results = []

        for plan in preview.plans:
            completed = self.execution_service.run(plan)
            results.append(
                ReencodeFileExecutionResult(
                    input_path=plan.input_path,
                    output_path=plan.output_path,
                    profile_name=plan.profile.name,
                    return_code=completed.returncode,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                )
            )
            if completed.returncode != 0:
                break

        jellyfin_title = JellyfinTitle(
            library_id=preview.title.library_id,
            library_name=preview.title.library_name,
            library_kind=preview.title.library_kind,
            item_id=preview.title.item_id,
            name=preview.title.name,
            path=preview.title.path,
        )
        return ReencodeTitleExecutionResult(
            title=jellyfin_title,
            output_root=preview.output_root,
            results=tuple(results),
        )

    def _build_output_path(
        self,
        output_root: Path,
        title: ReencodeTitle,
        relative_path: Path,
        scale_height: int,
    ) -> Path:
        target_directory = output_root / title.library_name / title.name / relative_path.parent
        return target_directory / f"{relative_path.stem}.av1-{scale_height}p.mkv"
