"""SQLite persistence for re-encode background jobs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .job_state import ReencodeJobState
from .models import ReencodeFileExecutionResult


class ReencodeJobStore:
    """Persist job and file progress so status survives backend restarts."""

    def __init__(self, database_path: Path | str) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reencode_jobs (
                    job_id TEXT PRIMARY KEY,
                    title_id TEXT NOT NULL,
                    title_name TEXT NOT NULL,
                    library_name TEXT NOT NULL,
                    output_root TEXT NOT NULL,
                    profile_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    total_files INTEGER NOT NULL,
                    completed_files INTEGER NOT NULL,
                    current_file TEXT,
                    current_output_path TEXT,
                    last_output_line TEXT,
                    error_message TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reencode_job_results (
                    job_id TEXT NOT NULL,
                    input_path TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    profile_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    return_code INTEGER NOT NULL,
                    stdout TEXT NOT NULL,
                    stderr TEXT NOT NULL,
                    PRIMARY KEY (job_id, input_path),
                    FOREIGN KEY (job_id) REFERENCES reencode_jobs(job_id)
                )
                """
            )

    def save_job(self, job: ReencodeJobState) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reencode_jobs (
                    job_id, title_id, title_name, library_name, output_root, profile_name,
                    status, created_at, started_at, finished_at, total_files, completed_files,
                    current_file, current_output_path, last_output_line, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    title_id=excluded.title_id,
                    title_name=excluded.title_name,
                    library_name=excluded.library_name,
                    output_root=excluded.output_root,
                    profile_name=excluded.profile_name,
                    status=excluded.status,
                    created_at=excluded.created_at,
                    started_at=excluded.started_at,
                    finished_at=excluded.finished_at,
                    total_files=excluded.total_files,
                    completed_files=excluded.completed_files,
                    current_file=excluded.current_file,
                    current_output_path=excluded.current_output_path,
                    last_output_line=excluded.last_output_line,
                    error_message=excluded.error_message
                """,
                (
                    job.job_id,
                    job.title_id,
                    job.title_name,
                    job.library_name,
                    job.output_root,
                    job.profile_name,
                    job.status,
                    job.created_at,
                    job.started_at,
                    job.finished_at,
                    job.total_files,
                    job.completed_files,
                    job.current_file,
                    job.current_output_path,
                    job.last_output_line,
                    job.error_message,
                ),
            )
            for result in job.results:
                self.save_result(connection, job.job_id, result)

    def save_result(
        self,
        connection: sqlite3.Connection,
        job_id: str,
        result: ReencodeFileExecutionResult,
    ) -> None:
        connection.execute(
            """
            INSERT INTO reencode_job_results (
                job_id, input_path, output_path, profile_name, status, return_code, stdout, stderr
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id, input_path) DO UPDATE SET
                output_path=excluded.output_path,
                profile_name=excluded.profile_name,
                status=excluded.status,
                return_code=excluded.return_code,
                stdout=excluded.stdout,
                stderr=excluded.stderr
            """,
            (
                job_id,
                str(result.input_path),
                str(result.output_path),
                result.profile_name,
                result.status,
                result.return_code,
                result.stdout,
                result.stderr,
            ),
        )

    def latest_job(self) -> ReencodeJobState | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM reencode_jobs
                ORDER BY created_at DESC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            return self._hydrate_job(connection, row)

    def active_job(self) -> ReencodeJobState | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM reencode_jobs
                WHERE status IN ('queued', 'running')
                ORDER BY created_at DESC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            return self._hydrate_job(connection, row)

    def mark_interrupted_jobs(self, finished_at: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE reencode_jobs
                SET status = 'interrupted',
                    finished_at = COALESCE(finished_at, ?),
                    error_message = COALESCE(error_message, 'Backend restarted while job was running.')
                WHERE status IN ('queued', 'running')
                """,
                (finished_at,),
            )

    def _hydrate_job(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
    ) -> ReencodeJobState:
        result_rows = connection.execute(
            """
            SELECT *
            FROM reencode_job_results
            WHERE job_id = ?
            ORDER BY input_path
            """,
            (row["job_id"],),
        ).fetchall()
        results = [
            ReencodeFileExecutionResult(
                input_path=Path(result_row["input_path"]),
                output_path=Path(result_row["output_path"]),
                profile_name=result_row["profile_name"],
                status=result_row["status"],
                return_code=result_row["return_code"],
                stdout=result_row["stdout"],
                stderr=result_row["stderr"],
            )
            for result_row in result_rows
        ]
        return ReencodeJobState(
            job_id=row["job_id"],
            title_id=row["title_id"],
            title_name=row["title_name"],
            library_name=row["library_name"],
            output_root=row["output_root"],
            profile_name=row["profile_name"],
            status=row["status"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            total_files=row["total_files"],
            completed_files=row["completed_files"],
            current_file=row["current_file"],
            current_output_path=row["current_output_path"],
            last_output_line=row["last_output_line"],
            error_message=row["error_message"],
            results=results,
        )
