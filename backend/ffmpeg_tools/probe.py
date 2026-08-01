"""ffmpeg probing using the bundled executable from imageio-ffmpeg."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
from utils import logger

from .models import MediaProbeResult, MediaStream

STREAM_PATTERN = re.compile(
    r"Stream #0:(?P<index>\d+)"
    r"(?:\((?P<language>[^)]+)\))?"
    r"(?:: (?P<title>[^:]+))?"
    r": (?P<stream_type>Video|Audio|Subtitle): "
    r"(?P<codec>[^,]+)"
    r"(?P<rest>.*)$"
)

RESOLUTION_PATTERN = re.compile(r"(?P<width>\d{2,5})x(?P<height>\d{2,5})")
SAMPLE_RATE_PATTERN = re.compile(r"(?P<sample_rate>\d{4,6}) Hz")
CHANNELS_PATTERN = re.compile(r"(?P<channels>\d+(?:\.\d+)?) channels|stereo|mono|5\.1")


class FFmpegProbeService:
    """Inspect media files with ffmpeg stderr output."""

    def __init__(self, ffmpeg_executable: str | None = None) -> None:
        self.ffmpeg_executable = self._resolve_ffmpeg_executable(ffmpeg_executable)

    def probe(self, input_path: Path | str) -> MediaProbeResult:
        resolved_input = Path(input_path)
        logger.info("Probing media input=%s ffmpeg=%s", resolved_input, self.ffmpeg_executable)
        process = subprocess.run(
            [self.ffmpeg_executable, "-hide_banner", "-i", str(resolved_input)],
            capture_output=True,
            text=True,
            check=False,
        )
        stderr = process.stderr
        if "Error opening input" in stderr or "Permission denied" in stderr:
            logger.error(
                "Probe failed input=%s return_code=%s stderr=%s",
                resolved_input,
                process.returncode,
                stderr.strip(),
            )
            raise RuntimeError(stderr.strip())

        container = self._parse_container(stderr)
        duration_text = self._parse_duration(stderr)
        bitrate_text = self._parse_bitrate(stderr)
        streams = tuple(self._parse_streams(stderr))
        return MediaProbeResult(
            input_path=resolved_input,
            container=container,
            duration_text=duration_text,
            bitrate_text=bitrate_text,
            streams=streams,
            raw_output=stderr,
        )

    def list_encoders(self) -> set[str]:
        logger.info("Listing ffmpeg encoders ffmpeg=%s", self.ffmpeg_executable)
        process = subprocess.run(
            [self.ffmpeg_executable, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        )
        encoders: set[str] = set()
        for line in process.stdout.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("Encoders:") or stripped.startswith("--"):
                continue
            parts = stripped.split()
            if len(parts) < 2:
                continue
            flags, name = parts[0], parts[1]
            if "V" not in flags and "A" not in flags and "S" not in flags:
                continue
            encoders.add(name)
        logger.info("Discovered %s ffmpeg encoders", len(encoders))
        return encoders

    def _parse_container(self, output: str) -> str | None:
        for line in output.splitlines():
            stripped = line.strip()
            if stripped.startswith("Input #0, "):
                return stripped.removeprefix("Input #0, ").split(", from ", 1)[0]
        return None

    def _parse_duration(self, output: str) -> str | None:
        for line in output.splitlines():
            stripped = line.strip()
            if not stripped.startswith("Duration: "):
                continue
            return stripped.split(",", 1)[0].removeprefix("Duration: ").strip()
        return None

    def _parse_bitrate(self, output: str) -> str | None:
        for line in output.splitlines():
            stripped = line.strip()
            if "bitrate:" not in stripped:
                continue
            return stripped.rsplit("bitrate:", 1)[1].strip()
        return None

    def _parse_streams(self, output: str) -> list[MediaStream]:
        streams: list[MediaStream] = []
        for raw_line in output.splitlines():
            line = raw_line.strip()
            match = STREAM_PATTERN.search(line)
            if match is None:
                continue

            stream_type = match.group("stream_type").lower()
            codec = self._normalize_codec(match.group("codec"))
            rest = match.group("rest").strip()
            width, height = self._parse_resolution(rest)
            channels = self._parse_channels(rest)
            sample_rate_hz = self._parse_sample_rate(rest)
            is_attached_picture = "attached pic" in rest.casefold()

            streams.append(
                MediaStream(
                    index=int(match.group("index")),
                    stream_type=stream_type,
                    codec=codec,
                    language=match.group("language"),
                    description=line,
                    width=width,
                    height=height,
                    channels=channels,
                    sample_rate_hz=sample_rate_hz,
                    is_attached_picture=is_attached_picture,
                )
            )
        return streams

    def _parse_resolution(self, text: str) -> tuple[int | None, int | None]:
        match = RESOLUTION_PATTERN.search(text)
        if match is None:
            return None, None
        return int(match.group("width")), int(match.group("height"))

    def _parse_sample_rate(self, text: str) -> int | None:
        match = SAMPLE_RATE_PATTERN.search(text)
        if match is None:
            return None
        return int(match.group("sample_rate"))

    def _parse_channels(self, text: str) -> int | None:
        lowered = text.casefold()
        if "mono" in lowered:
            return 1
        if "stereo" in lowered:
            return 2
        if "5.1" in lowered:
            return 6

        match = CHANNELS_PATTERN.search(lowered)
        if match is None:
            return None

        value = match.group("channels")
        if value is None:
            return None
        if "." in value:
            return int(float(value))
        return int(value)

    def _normalize_codec(self, codec_text: str) -> str:
        normalized = codec_text.strip().split(" ", 1)[0]
        return normalized.casefold()

    def _resolve_ffmpeg_executable(self, ffmpeg_executable: str | None) -> str:
        if ffmpeg_executable:
            candidate = Path(ffmpeg_executable)
            if candidate.is_file():
                return str(candidate)
            return ffmpeg_executable

        return imageio_ffmpeg.get_ffmpeg_exe()
