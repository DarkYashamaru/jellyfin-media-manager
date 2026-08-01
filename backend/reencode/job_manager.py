"""Singleton background job manager for re-encode execution."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, Thread
from uuid import uuid4

from ffmpeg_tools import FFmpegExecutionService
from utils import logger

from .job_state import ReencodeJobState
from .job_store import ReencodeJobStore
from .models import ReencodeFileExecutionResult, ReencodePlanPreview


class ReencodeJobManager:
    """Run at most one re-encode job at a time and expose progress snapshots."""

    def __init__(
        self,
        execution_service: FFmpegExecutionService,
        job_store: ReencodeJobStore,
    ) -> None:
        self.execution_service = execution_service
        self.job_store = job_store
        self._lock = Lock()
        self.job_store.mark_interrupted_jobs(self._now())
        self._current_job: ReencodeJobState | None = None
        self._latest_job: ReencodeJobState | None = self.job_store.latest_job()

    def start_job(self, preview: ReencodePlanPreview) -> ReencodeJobState:
        with self._lock:
            if self._current_job is not None and self._current_job.status in {
                "queued",
                "running",
            }:
                raise RuntimeError("Another re-encode job is already running.")

            job = ReencodeJobState(
                job_id=str(uuid4()),
                title_id=preview.title.item_id,
                title_name=preview.title.name,
                library_name=preview.title.library_name,
                output_root=str(preview.output_root),
                profile_name=preview.plans[0].profile.name if preview.plans else "",
                status="queued",
                created_at=self._now(),
                total_files=len(preview.plans),
            )
            self._current_job = job
            self._latest_job = job
            self.job_store.save_job(job)
            logger.info(
                "Queued re-encode job job_id=%s title_id=%s title_name=%s profile=%s output_root=%s total_files=%s",
                job.job_id,
                job.title_id,
                job.title_name,
                job.profile_name,
                job.output_root,
                job.total_files,
            )

        worker = Thread(
            target=self._run_job,
            args=(job.job_id, preview),
            daemon=True,
            name=f"reencode-job-{job.job_id}",
        )
        worker.start()
        return self.snapshot(job.job_id)

    def snapshot(self, job_id: str | None = None) -> ReencodeJobState | None:
        with self._lock:
            candidate = self._latest_job if job_id is None else self._find_job(job_id)
            if candidate is None:
                return None
            return self._clone(candidate)

    def active_job(self) -> ReencodeJobState | None:
        with self._lock:
            if self._current_job is None:
                return None
            if self._current_job.status not in {"queued", "running"}:
                return None
            return self._clone(self._current_job)

    def _run_job(self, job_id: str, preview: ReencodePlanPreview) -> None:
        try:
            self._update(job_id, status="running", started_at=self._now())
            logger.info("Started re-encode job job_id=%s files=%s", job_id, len(preview.plans))

            for index, plan in enumerate(preview.plans, start=1):
                if self._output_already_done(plan.output_path):
                    logger.info(
                        "Skipping existing output job_id=%s file_index=%s input=%s output=%s",
                        job_id,
                        index,
                        plan.input_path,
                        plan.output_path,
                    )
                    result = ReencodeFileExecutionResult(
                        input_path=plan.input_path,
                        output_path=plan.output_path,
                        profile_name=plan.profile.name,
                        status="skipped",
                        return_code=0,
                        stdout="Skipped because output file already exists.",
                        stderr="",
                    )
                    with self._lock:
                        job = self._find_job(job_id)
                        if job is None:
                            return
                        job.results.append(result)
                        job.completed_files = index
                        job.last_output_line = f"Skipped existing output for {plan.input_path}"
                        self.job_store.save_job(job)
                    continue

                logger.info(
                    "Starting plan in job job_id=%s file_index=%s/%s input=%s output=%s codec=%s hardware=%s",
                    job_id,
                    index,
                    len(preview.plans),
                    plan.input_path,
                    plan.output_path,
                    plan.selected_video_codec,
                    plan.uses_hardware_encoder,
                )
                self._update(
                    job_id,
                    current_file=str(plan.input_path),
                    current_output_path=str(plan.output_path),
                    last_output_line=f"Starting file {index} of {len(preview.plans)}",
                )
                completed = self.execution_service.run_with_output_callback(
                    plan,
                    lambda line, job_id=job_id: self._update(
                        job_id,
                        last_output_line=line.strip() or None,
                    ),
                )
                result = ReencodeFileExecutionResult(
                    input_path=plan.input_path,
                    output_path=plan.output_path,
                    profile_name=plan.profile.name,
                    status="completed" if completed.returncode == 0 else "failed",
                    return_code=completed.returncode,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                )

                with self._lock:
                    job = self._find_job(job_id)
                    if job is None:
                        return
                    job.results.append(result)
                    job.completed_files = index
                    self.job_store.save_job(job)

                if completed.returncode != 0:
                    logger.error(
                        "Job failed job_id=%s input=%s output=%s return_code=%s",
                        job_id,
                        plan.input_path,
                        plan.output_path,
                        completed.returncode,
                    )
                    self._update(
                        job_id,
                        status="failed",
                        finished_at=self._now(),
                        error_message=f"Encoding failed for {plan.input_path}",
                    )
                    self._clear_current(job_id)
                    return

            logger.info("Completed re-encode job job_id=%s", job_id)
            self._update(
                job_id,
                status="completed",
                finished_at=self._now(),
                current_file=None,
                current_output_path=None,
                last_output_line="Encoding completed successfully.",
            )
            self._clear_current(job_id)
        except Exception:
            logger.exception("Unhandled exception while running re-encode job job_id=%s", job_id)
            self._update(
                job_id,
                status="failed",
                finished_at=self._now(),
                error_message="Unhandled backend exception while running the encoding job.",
            )
            self._clear_current(job_id)

    def _update(self, job_id: str, **fields: object) -> None:
        with self._lock:
            job = self._find_job(job_id)
            if job is None:
                return
            for name, value in fields.items():
                setattr(job, name, value)
            self.job_store.save_job(job)

    def _clear_current(self, job_id: str) -> None:
        with self._lock:
            if self._current_job is not None and self._current_job.job_id == job_id:
                self._current_job = None

    def _find_job(self, job_id: str) -> ReencodeJobState | None:
        if self._current_job is not None and self._current_job.job_id == job_id:
            return self._current_job
        if self._latest_job is not None and self._latest_job.job_id == job_id:
            return self._latest_job
        return None

    def _clone(self, job: ReencodeJobState) -> ReencodeJobState:
        return ReencodeJobState(
            job_id=job.job_id,
            title_id=job.title_id,
            title_name=job.title_name,
            library_name=job.library_name,
            output_root=job.output_root,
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
            results=list(job.results),
        )

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _output_already_done(self, output_path: Path | str) -> bool:
        resolved_output = Path(output_path)
        return resolved_output.is_file() and resolved_output.stat().st_size > 0
