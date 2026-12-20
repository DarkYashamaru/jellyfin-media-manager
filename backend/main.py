from __future__ import annotations

from contextlib import suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import uvicorn

from analysis import MediaAnalysisService
from config import load_app_config
from database.manager import DatabaseManager
from ffmpeg_tools import (
    EncoderPlanner,
    FFmpegExecutionService,
    FFmpegProbeService,
    ProfileRegistry,
    ShowTranscodeService,
)
from filesystem import FileSystemService
from jellyfin import JellyfinLibraryKind, JellyfinLibraryService, JellyfinManager
from reencode.job_manager import ReencodeJobManager, ReencodeJobState
from reencode.job_store import ReencodeJobStore
from reencode.models import ReencodeInspection, ReencodePlanPreview
from reencode.profile_validator import ReencodeProfileValidator
from reencode.service import ReencodeService
from utils import logger

PROFILES_PATH = Path(__file__).resolve().parent / "ffmpeg_tools" / "profiles.json"
APP_CONFIG = load_app_config()
FRONTEND_DIST_PATH = APP_CONFIG.frontend_dist_path.resolve()
JOB_MANAGER = ReencodeJobManager(
    FFmpegExecutionService(
        FFmpegProbeService(str(APP_CONFIG.ffmpeg_path)).ffmpeg_executable
    ),
    ReencodeJobStore(APP_CONFIG.reencode_jobs_db_path),
)


class HealthResponse(BaseModel):
    status: str
    service: str


class LibraryResponse(BaseModel):
    id: str
    name: str
    kind: str
    collection_type: str | None
    source_paths: list[str]
    missing_source_paths: list[str]


class AnalysisLibraryResponse(BaseModel):
    id: str
    name: str
    kind: str


class UnwatchedTitleResponse(BaseModel):
    library_name: str
    library_kind: str
    title_name: str
    title_path: str | None
    size_bytes: int


class ReencodeLibraryResponse(BaseModel):
    id: str
    name: str
    kind: str


class ReencodeTitleResponse(BaseModel):
    library_id: str
    library_name: str
    library_kind: str
    item_id: str
    name: str
    path: str | None
    size_bytes: int
    is_unwatched: bool
    inspection_state: str


class ReencodeStreamResponse(BaseModel):
    index: int
    stream_type: str
    codec: str
    language: str | None
    description: str
    width: int | None
    height: int | None
    channels: int | None
    sample_rate_hz: int | None
    is_attached_picture: bool


class ReencodeProbeResponse(BaseModel):
    input_path: str
    container: str | None
    duration_text: str | None
    bitrate_text: str | None
    streams: list[ReencodeStreamResponse]


class ReencodeVideoFileResponse(BaseModel):
    input_path: str
    relative_path: str
    stream_layout_signature: str
    stream_layout_label: str
    probe: ReencodeProbeResponse


class ReencodeLayoutGroupResponse(BaseModel):
    signature: str
    label: str
    file_count: int
    sample_relative_paths: list[str]


class ReencodeProfileOptionResponse(BaseModel):
    name: str
    description: str
    scale_height: int
    video_crf: int
    audio_codec: str
    audio_bitrate: str
    copy_subtitles: bool


class ReencodeInspectionResponse(BaseModel):
    title: ReencodeTitleResponse
    available_profiles: list[ReencodeProfileOptionResponse]
    layout_groups: list[ReencodeLayoutGroupResponse]
    video_files: list[ReencodeVideoFileResponse]


class ReencodePlanFileResponse(BaseModel):
    input_path: str
    output_path: str
    profile_name: str
    selected_video_codec: str
    uses_hardware_encoder: bool
    video_action: str
    audio_action: str
    subtitle_action: str
    ffmpeg_args: list[str]


class ReencodePlanPreviewResponse(BaseModel):
    title: ReencodeTitleResponse
    output_root: str
    profile_name: str
    plans: list[ReencodePlanFileResponse]


class ReencodePlanRequest(BaseModel):
    output_root: str = Field(min_length=1)
    profile_name: str = Field(min_length=1)


class ReencodeJobFileResponse(BaseModel):
    input_path: str
    output_path: str
    profile_name: str
    status: str
    return_code: int
    stdout: str
    stderr: str


class ReencodeJobResponse(BaseModel):
    job_id: str
    title_id: str
    title_name: str
    library_name: str
    profile_name: str
    status: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    total_files: int
    completed_files: int
    current_file: str | None
    current_output_path: str | None
    last_output_line: str | None
    error_message: str | None
    output_root: str
    results: list[ReencodeJobFileResponse]


class ReencodeJobStartResponse(BaseModel):
    job_id: str
    status: str
    title_id: str
    title_name: str
    library_name: str
    total_files: int
    output_root: str
    profile_name: str


class ReencodeJobConflictResponse(BaseModel):
    title_id: str
    title_name: str
    profile_name: str
    status: str


def _build_shared_services() -> tuple[
    JellyfinManager,
    DatabaseManager,
    JellyfinLibraryService,
    FileSystemService,
    MediaAnalysisService,
]:
    playback_manager = DatabaseManager(APP_CONFIG.playback_reporting_db_path)
    jellyfin_manager = JellyfinManager(APP_CONFIG.jellyfin_db_path)
    library_service = JellyfinLibraryService(
        manager=jellyfin_manager,
        root_path=APP_CONFIG.jellyfin_root_path,
    )
    filesystem_service = FileSystemService()
    analysis_service = MediaAnalysisService(
        playback_manager=playback_manager,
        library_service=library_service,
        filesystem_service=filesystem_service,
    )
    return (
        jellyfin_manager,
        playback_manager,
        library_service,
        filesystem_service,
        analysis_service,
    )


def _build_reencode_service() -> tuple[ReencodeService, JellyfinManager, DatabaseManager]:
    (
        jellyfin_manager,
        playback_manager,
        library_service,
        filesystem_service,
        analysis_service,
    ) = _build_shared_services()
    profile_registry = ProfileRegistry(PROFILES_PATH)
    probe_service = FFmpegProbeService(str(APP_CONFIG.ffmpeg_path))
    planner = EncoderPlanner()
    execution_service = FFmpegExecutionService(probe_service.ffmpeg_executable)
    transcoder = ShowTranscodeService(
        probe_service=probe_service,
        planner=planner,
        execution_service=execution_service,
        profile_registry=profile_registry,
    )
    reencode_service = ReencodeService(
        library_service=library_service,
        analysis_service=analysis_service,
        filesystem_service=filesystem_service,
        profile_registry=profile_registry,
        probe_service=probe_service,
        planner=planner,
        execution_service=execution_service,
        transcoder=transcoder,
        profile_validator=ReencodeProfileValidator(),
    )
    return reencode_service, jellyfin_manager, playback_manager


def _close_managers(*managers: object) -> None:
    for manager in managers:
        with suppress(Exception):
            close = getattr(manager, "close", None)
            if callable(close):
                close()


def _map_library_response() -> list[LibraryResponse]:
    manager = JellyfinManager(APP_CONFIG.jellyfin_db_path)
    service = JellyfinLibraryService(
        manager=manager,
        root_path=APP_CONFIG.jellyfin_root_path,
    )
    try:
        return [
            LibraryResponse(
                id=library.id,
                name=library.name,
                kind=library.kind.value,
                collection_type=library.collection_type,
                source_paths=[str(path) for path in library.source_paths],
                missing_source_paths=[str(path) for path in library.missing_source_paths],
            )
            for library in service.list_libraries()
        ]
    finally:
        _close_managers(manager)


def _map_analysis_library_response() -> list[AnalysisLibraryResponse]:
    manager = JellyfinManager(APP_CONFIG.jellyfin_db_path)
    service = JellyfinLibraryService(
        manager=manager,
        root_path=APP_CONFIG.jellyfin_root_path,
    )
    try:
        return [
            AnalysisLibraryResponse(
                id=library.id,
                name=library.name,
                kind=library.kind.value,
            )
            for library in service.list_libraries()
            if library.kind is not JellyfinLibraryKind.OTHER
        ]
    finally:
        _close_managers(manager)


def _map_unwatched_titles(library_name: str) -> list[UnwatchedTitleResponse]:
    (
        jellyfin_manager,
        playback_manager,
        library_service,
        filesystem_service,
        analysis_service,
    ) = _build_shared_services()
    try:
        return [
            UnwatchedTitleResponse(
                library_name=title.library_name,
                library_kind=title.library_kind.value,
                title_name=title.title_name,
                title_path=str(title.title_path) if title.title_path else None,
                size_bytes=title.size_bytes,
            )
            for title in analysis_service.get_unplayed_titles_for_library(library_name)
        ]
    finally:
        _close_managers(playback_manager, jellyfin_manager)


def _map_reencode_title(title, inspection_state: str = "not_analyzed") -> ReencodeTitleResponse:
    return ReencodeTitleResponse(
        library_id=title.library_id,
        library_name=title.library_name,
        library_kind=title.library_kind.value,
        item_id=title.item_id,
        name=title.name,
        path=str(title.path) if title.path else None,
        size_bytes=title.size_bytes,
        is_unwatched=title.is_unwatched,
        inspection_state=inspection_state,
    )


def _map_probe(probe_result) -> ReencodeProbeResponse:
    return ReencodeProbeResponse(
        input_path=str(probe_result.input_path),
        container=probe_result.container,
        duration_text=probe_result.duration_text,
        bitrate_text=probe_result.bitrate_text,
        streams=[
            ReencodeStreamResponse(
                index=stream.index,
                stream_type=stream.stream_type,
                codec=stream.codec,
                language=stream.language,
                description=stream.description,
                width=stream.width,
                height=stream.height,
                channels=stream.channels,
                sample_rate_hz=stream.sample_rate_hz,
                is_attached_picture=stream.is_attached_picture,
            )
            for stream in probe_result.streams
        ],
    )


def _map_inspection(inspection: ReencodeInspection) -> ReencodeInspectionResponse:
    return ReencodeInspectionResponse(
        title=_map_reencode_title(inspection.title, inspection_state="not_analyzed"),
        available_profiles=[
            ReencodeProfileOptionResponse(
                name=profile.name,
                description=profile.description,
                scale_height=profile.scale_height,
                video_crf=profile.video_crf,
                audio_codec=profile.audio_codec,
                audio_bitrate=profile.audio_bitrate,
                copy_subtitles=profile.copy_subtitles,
            )
            for profile in inspection.available_profiles
        ],
        layout_groups=[
            ReencodeLayoutGroupResponse(
                signature=group.signature,
                label=group.label,
                file_count=len(group.video_files),
                sample_relative_paths=[
                    str(video_file.relative_path)
                    for video_file in group.video_files[:3]
                ],
            )
            for group in inspection.layout_groups
        ],
        video_files=[
            ReencodeVideoFileResponse(
                input_path=str(video_file.input_path),
                relative_path=str(video_file.relative_path),
                stream_layout_signature=video_file.stream_layout_signature,
                stream_layout_label=video_file.stream_layout_label,
                probe=_map_probe(video_file.probe_result),
            )
            for video_file in inspection.video_files
        ],
    )


def _map_plan(preview: ReencodePlanPreview) -> ReencodePlanPreviewResponse:
    return ReencodePlanPreviewResponse(
        title=_map_reencode_title(preview.title, inspection_state="ready"),
        output_root=str(preview.output_root),
        profile_name=preview.plans[0].profile.name if preview.plans else "",
        plans=[
            ReencodePlanFileResponse(
                input_path=str(plan.input_path),
                output_path=str(plan.output_path),
                profile_name=plan.profile.name,
                selected_video_codec=plan.selected_video_codec,
                uses_hardware_encoder=plan.uses_hardware_encoder,
                video_action=plan.video_plan.action,
                audio_action=plan.audio_plan.action,
                subtitle_action=plan.subtitle_plan.action,
                ffmpeg_args=list(plan.ffmpeg_args),
            )
            for plan in preview.plans
        ],
    )


def _map_job(job: ReencodeJobState) -> ReencodeJobResponse:
    return ReencodeJobResponse(
        job_id=job.job_id,
        title_id=job.title_id,
        title_name=job.title_name,
        library_name=job.library_name,
        profile_name=job.profile_name,
        status=job.status,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        total_files=job.total_files,
        completed_files=job.completed_files,
        current_file=job.current_file,
        current_output_path=job.current_output_path,
        last_output_line=job.last_output_line,
        error_message=job.error_message,
        output_root=job.output_root,
        results=[
            ReencodeJobFileResponse(
                input_path=str(result.input_path),
                output_path=str(result.output_path),
                profile_name=result.profile_name,
                status=result.status,
                return_code=result.return_code,
                stdout=result.stdout,
                stderr=result.stderr,
            )
            for result in job.results
        ],
    )


def create_app() -> FastAPI:
    app = FastAPI(title="jellyfin-media-manager")

    @app.get("/api/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        return HealthResponse(status="ok", service="backend")

    @app.get("/api/libraries", response_model=list[LibraryResponse])
    async def get_libraries() -> list[LibraryResponse]:
        return _map_library_response()

    @app.get("/api/analysis/libraries", response_model=list[AnalysisLibraryResponse])
    async def get_analysis_libraries() -> list[AnalysisLibraryResponse]:
        return _map_analysis_library_response()

    @app.get(
        "/api/analysis/libraries/{library_name}/unwatched",
        response_model=list[UnwatchedTitleResponse],
    )
    async def get_unwatched_titles(library_name: str) -> list[UnwatchedTitleResponse]:
        try:
            return _map_unwatched_titles(library_name)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/reencode/libraries",
        response_model=list[ReencodeLibraryResponse],
    )
    async def get_reencode_libraries() -> list[ReencodeLibraryResponse]:
        service, jellyfin_manager, playback_manager = _build_reencode_service()
        try:
            return [
                ReencodeLibraryResponse(id=library_id, name=name, kind=kind)
                for library_id, name, kind in service.list_libraries()
            ]
        finally:
            _close_managers(playback_manager, jellyfin_manager)

    @app.get(
        "/api/reencode/libraries/{library_name}/titles",
        response_model=list[ReencodeTitleResponse],
    )
    async def get_reencode_titles(
        library_name: str,
        scope: str = Query(default="unwatched"),
        limit: int = Query(default=100, ge=1, le=100),
    ) -> list[ReencodeTitleResponse]:
        service, jellyfin_manager, playback_manager = _build_reencode_service()
        try:
            return [
                _map_reencode_title(title)
                for title in service.list_titles(library_name, scope=scope, limit=limit)
            ]
        except ValueError as exc:
            status_code = 404 if "not found" in str(exc).casefold() else 400
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc
        finally:
            _close_managers(playback_manager, jellyfin_manager)

    @app.get(
        "/api/reencode/titles/{title_id}/inspection",
        response_model=ReencodeInspectionResponse,
    )
    async def inspect_reencode_title(title_id: str) -> ReencodeInspectionResponse:
        service, jellyfin_manager, playback_manager = _build_reencode_service()
        try:
            return _map_inspection(service.inspect_title(title_id))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        finally:
            _close_managers(playback_manager, jellyfin_manager)

    @app.post(
        "/api/reencode/titles/{title_id}/plan",
        response_model=ReencodePlanPreviewResponse,
    )
    async def preview_reencode_plan(
        title_id: str,
        request: ReencodePlanRequest,
    ) -> ReencodePlanPreviewResponse:
        service, jellyfin_manager, playback_manager = _build_reencode_service()
        try:
            return _map_plan(
                service.build_plan_preview(
                    title_id,
                    request.output_root,
                    request.profile_name,
                )
            )
        except ValueError as exc:
            message = str(exc)
            status_code = 404 if "not found" in message.casefold() else 400
            raise HTTPException(status_code=status_code, detail=message) from exc
        finally:
            _close_managers(playback_manager, jellyfin_manager)

    @app.post(
        "/api/reencode/titles/{title_id}/jobs",
        response_model=ReencodeJobStartResponse,
    )
    async def start_reencode_job(
        title_id: str,
        request: ReencodePlanRequest,
    ) -> ReencodeJobStartResponse:
        active_job = JOB_MANAGER.active_job()
        if active_job is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Another re-encode job is already running. "
                    f"Active title: {active_job.title_name}"
                ),
            )

        service, jellyfin_manager, playback_manager = _build_reencode_service()
        try:
            logger.info(
                "Received start job request title_id=%s profile=%s output_root=%s",
                title_id,
                request.profile_name,
                request.output_root,
            )
            preview = service.build_plan_preview(
                title_id,
                request.output_root,
                request.profile_name,
            )
            job = JOB_MANAGER.start_job(preview)
            return ReencodeJobStartResponse(
                job_id=job.job_id,
                status=job.status,
                title_id=job.title_id,
                title_name=job.title_name,
                library_name=job.library_name,
                total_files=job.total_files,
                output_root=job.output_root,
                profile_name=job.profile_name,
            )
        except ValueError as exc:
            message = str(exc)
            status_code = 404 if "not found" in message.casefold() else 400
            raise HTTPException(status_code=status_code, detail=message) from exc
        except Exception as exc:
            logger.exception(
                "Unhandled exception while starting re-encode job title_id=%s profile=%s output_root=%s",
                title_id,
                request.profile_name,
                request.output_root,
            )
            raise HTTPException(
                status_code=500,
                detail="Unhandled backend exception while starting the re-encode job.",
            ) from exc
        finally:
            _close_managers(playback_manager, jellyfin_manager)

    @app.get(
        "/api/reencode/jobs/current",
        response_model=ReencodeJobResponse | None,
    )
    async def get_current_reencode_job() -> ReencodeJobResponse | None:
        job = JOB_MANAGER.active_job()
        if job is None:
            return None
        return _map_job(job)

    @app.get(
        "/api/reencode/jobs/latest",
        response_model=ReencodeJobResponse | None,
    )
    async def get_latest_reencode_job() -> ReencodeJobResponse | None:
        job = JOB_MANAGER.snapshot()
        if job is None:
            return None
        return _map_job(job)

    if FRONTEND_DIST_PATH.exists():
        assets_path = FRONTEND_DIST_PATH / "assets"
        if assets_path.exists():
            app.mount(
                "/assets",
                StaticFiles(directory=str(assets_path)),
                name="frontend-assets",
            )

        favicon_path = FRONTEND_DIST_PATH / "favicon.ico"

        @app.get("/", include_in_schema=False)
        async def serve_frontend_index() -> FileResponse:
            return FileResponse(FRONTEND_DIST_PATH / "index.html")

        @app.get("/favicon.ico", include_in_schema=False)
        async def serve_frontend_favicon() -> FileResponse:
            return FileResponse(favicon_path)

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_frontend_routes(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")

            candidate_path = (FRONTEND_DIST_PATH / full_path).resolve()
            if candidate_path.is_file() and candidate_path.is_relative_to(FRONTEND_DIST_PATH):
                return FileResponse(candidate_path)

            return FileResponse(FRONTEND_DIST_PATH / "index.html")

    return app


app = create_app()


def main() -> int:
    app_config = load_app_config()
    uvicorn.run(app, host=app_config.api_host, port=app_config.api_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
