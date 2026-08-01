"""ffmpeg execution helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable, TextIO

from utils import logger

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
        command = self.build_command(plan)
        logger.info(
            "Running ffmpeg plan input=%s output=%s profile=%s codec=%s hardware=%s command=%s",
            plan.input_path,
            plan.output_path,
            plan.profile.name,
            plan.selected_video_codec,
            plan.uses_hardware_encoder,
            " ".join(command),
        )
        completed = subprocess.run(
            command,
            check=False,
            text=True,
            capture_output=True,
        )
        if completed.returncode != 0:
            logger.error(
                "ffmpeg failed return_code=%s input=%s output=%s stdout=%s stderr=%s",
                completed.returncode,
                plan.input_path,
                plan.output_path,
                completed.stdout.strip(),
                completed.stderr.strip(),
            )
        else:
            logger.info(
                "ffmpeg completed return_code=0 input=%s output=%s",
                plan.input_path,
                plan.output_path,
            )
        return completed

    def run_with_live_output(
        self,
        plan: EncodingPlan,
        output_stream: TextIO,
    ) -> int:
        self.ensure_output_directory(plan.output_path)
        command = self.build_command(plan)
        logger.info(
            "Running ffmpeg with live output input=%s output=%s profile=%s codec=%s hardware=%s command=%s",
            plan.input_path,
            plan.output_path,
            plan.profile.name,
            plan.selected_video_codec,
            plan.uses_hardware_encoder,
            " ".join(command),
        )
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        try:
            assert process.stdout is not None
            for line in process.stdout:
                logger.info("ffmpeg live output input=%s line=%s", plan.input_path, line.rstrip())
                output_stream.write(line)
                output_stream.flush()
            return_code = process.wait()
            logger.info(
                "ffmpeg live output finished return_code=%s input=%s output=%s",
                return_code,
                plan.input_path,
                plan.output_path,
            )
            return return_code
        except KeyboardInterrupt:
            process.terminate()
            try:
                return process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                return process.wait()

    def run_with_output_callback(
        self,
        plan: EncodingPlan,
        on_output: Callable[[str], None],
    ) -> subprocess.CompletedProcess[str]:
        self.ensure_output_directory(plan.output_path)
        command = self.build_command(plan)
        logger.info(
            "Running ffmpeg with callback input=%s output=%s profile=%s codec=%s hardware=%s command=%s",
            plan.input_path,
            plan.output_path,
            plan.profile.name,
            plan.selected_video_codec,
            plan.uses_hardware_encoder,
            " ".join(command),
        )
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        output_lines: list[str] = []
        try:
            assert process.stdout is not None
            for line in process.stdout:
                output_lines.append(line)
                logger.info("ffmpeg output input=%s line=%s", plan.input_path, line.rstrip())
                on_output(line)
            return_code = process.wait()
            combined_output = "".join(output_lines)
            if return_code != 0:
                logger.error(
                    "ffmpeg callback run failed return_code=%s input=%s output=%s output=%s",
                    return_code,
                    plan.input_path,
                    plan.output_path,
                    combined_output.strip(),
                )
            else:
                logger.info(
                    "ffmpeg callback run completed return_code=0 input=%s output=%s",
                    plan.input_path,
                    plan.output_path,
                )
            return subprocess.CompletedProcess(
                args=command,
                returncode=return_code,
                stdout=combined_output,
                stderr="",
            )
        except KeyboardInterrupt:
            process.terminate()
            try:
                return_code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                return_code = process.wait()
            combined_output = "".join(output_lines)
            logger.warning(
                "ffmpeg callback run interrupted return_code=%s input=%s output=%s output=%s",
                return_code,
                plan.input_path,
                plan.output_path,
                combined_output.strip(),
            )
            return subprocess.CompletedProcess(
                args=command,
                returncode=return_code,
                stdout=combined_output,
                stderr="",
            )
