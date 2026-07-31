"""ffmpeg execution helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TextIO

from .models import EncodingPlan


class FFmpegExecutionService:
    """Run ffmpeg encoding commands built by the planner."""

    def __init__(self, ffmpeg_executable: str) -> None:
        self.ffmpeg_executable = ffmpeg_executable

    def ensure_output_directory(self, output_path: Path | str) -> None:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    def build_command(self, plan: EncodingPlan) -> tuple[str, ...]:
        return (self.ffmpeg_executable, *plan.ffmpeg_args)

    def run(self, plan: EncodingPlan) -> subprocess.CompletedProcess[str]:
        self.ensure_output_directory(plan.output_path)
        return subprocess.run(
            self.build_command(plan),
            check=False,
            text=True,
            capture_output=True,
        )

    def run_with_live_output(
        self,
        plan: EncodingPlan,
        output_stream: TextIO,
    ) -> int:
        self.ensure_output_directory(plan.output_path)
        process = subprocess.Popen(
            self.build_command(plan),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        try:
            assert process.stdout is not None
            for line in process.stdout:
                output_stream.write(line)
                output_stream.flush()
            return process.wait()
        except KeyboardInterrupt:
            process.terminate()
            try:
                return process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                return process.wait()
