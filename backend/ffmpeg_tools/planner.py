"""Build an encoding plan from a probe result and a matched profile."""

from __future__ import annotations

from pathlib import Path
import math

from .models import EncodingPlan, EncodingProfile, MediaProbeResult, StreamPlan

RAW_AUDIO_CODECS = {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "flac", "truehd"}
HARDWARE_ENCODER_PRIORITY = ("av1_qsv", "av1_vaapi", "av1_nvenc")
QSV_DECODER_BY_CODEC = {
    "h264": "h264_qsv",
    "hevc": "hevc_qsv",
    "mpeg2video": "mpeg2_qsv",
    "vc1": "vc1_qsv",
    "vp8": "vp8_qsv",
    "vp9": "vp9_qsv",
    "av1": "av1_qsv",
}


class EncoderPlanner:
    """Translate probe results into reusable ffmpeg encoding plans."""

    def __init__(self, qsv_device_path: str = "/dev/dri/renderD128") -> None:
        self.qsv_device_path = qsv_device_path

    def build_plan(
        self,
        probe_result: MediaProbeResult,
        profile: EncodingProfile,
        available_video_encoders: set[str] | None = None,
        output_path: Path | str | None = None,
        output_directory: Path | str | None = None,
        sample_duration_seconds: int | None = None,
    ) -> EncodingPlan:
        selected_video_codec = self._select_video_codec(
            profile,
            available_video_encoders or set(),
        )
        uses_hardware_encoder = self._is_hardware_encoder(selected_video_codec)
        primary_video = probe_result.video_streams[0]
        video_plan = StreamPlan(
            action=f"re-encode to {selected_video_codec} {profile.scale_height}p",
            reason=(
                f"source video is {primary_video.codec} "
                f"{primary_video.width}x{primary_video.height}; target is AV1 at {profile.scale_height}p"
            ),
        )

        raw_audio_present = any(
            stream.codec.casefold() in RAW_AUDIO_CODECS
            for stream in probe_result.audio_streams
        )
        compressed_audio_present = any(
            stream.codec.casefold() not in RAW_AUDIO_CODECS
            for stream in probe_result.audio_streams
        )
        if raw_audio_present and compressed_audio_present:
            audio_plan = StreamPlan(
                action=(
                    f"re-encode raw/lossless audio streams to {profile.audio_codec} "
                    f"{profile.audio_bitrate} and copy compressed audio streams"
                ),
                reason=(
                    "the file contains both raw/lossless and compressed audio streams; "
                    "only the raw streams should be compressed"
                ),
            )
        elif raw_audio_present:
            audio_plan = StreamPlan(
                action=f"re-encode audio to {profile.audio_codec} {profile.audio_bitrate}",
                reason="at least one audio stream is raw/lossless and should be compressed",
            )
        else:
            audio_plan = StreamPlan(
                action="copy compressed audio streams",
                reason="audio streams are already compressed; keep them unless later profiles say otherwise",
            )

        subtitle_plan = StreamPlan(
            action="copy subtitle streams" if profile.copy_subtitles else "drop subtitle streams",
            reason="keep existing subtitle streams for compatibility" if profile.copy_subtitles else "profile disables subtitle copy",
        )

        output_path = self._build_output_path(
            probe_result.input_path,
            output_path,
            output_directory,
            profile.scale_height,
            sample_duration_seconds,
        )
        ffmpeg_args = self._build_ffmpeg_args(
            probe_result.input_path,
            output_path,
            probe_result,
            profile,
            selected_video_codec,
            raw_audio_present,
            sample_duration_seconds,
        )
        return EncodingPlan(
            input_path=probe_result.input_path,
            output_path=output_path,
            profile=profile,
            selected_video_codec=selected_video_codec,
            uses_hardware_encoder=uses_hardware_encoder,
            video_plan=video_plan,
            audio_plan=audio_plan,
            subtitle_plan=subtitle_plan,
            output_extension=".mkv",
            ffmpeg_args=ffmpeg_args,
        )

    def _build_ffmpeg_args(
        self,
        input_path: Path,
        output_path: Path,
        probe_result: MediaProbeResult,
        profile: EncodingProfile,
        selected_video_codec: str,
        raw_audio_present: bool,
        sample_duration_seconds: int | None,
    ) -> tuple[str, ...]:
        audio_codec_args = self._build_audio_codec_args(
            profile,
            probe_result.audio_streams,
        )
        subtitle_args = ("-c:s", "copy") if profile.copy_subtitles else ("-sn",)
        sample_args = (
            ("-t", str(sample_duration_seconds))
            if sample_duration_seconds is not None
            else ()
        )
        encoder_input_args = self._build_encoder_input_args(
            selected_video_codec,
            probe_result,
        )
        return (
            *encoder_input_args,
            "-i",
            str(input_path),
            *sample_args,
            *self._build_map_args(probe_result),
            "-c:v",
            selected_video_codec,
            *self._build_video_tuning_args(selected_video_codec, profile),
            *self._build_video_quality_args(selected_video_codec, profile),
            "-vf",
            self._build_video_filter(selected_video_codec, probe_result, profile.scale_height),
            *audio_codec_args,
            *subtitle_args,
            "-map_chapters",
            "0",
            str(output_path),
        )

    def _build_output_path(
        self,
        input_path: Path,
        output_path: Path | str | None,
        output_directory: Path | str | None,
        scale_height: int,
        sample_duration_seconds: int | None,
    ) -> Path:
        if output_path is not None:
            return Path(output_path)

        if output_directory is None:
            base_directory = input_path.parent
        else:
            base_directory = Path(output_directory)

        suffix = "sample" if sample_duration_seconds is not None else "full"
        return base_directory / f"{input_path.stem}.av1-{scale_height}p.{suffix}.mkv"

    def _select_video_codec(
        self,
        profile: EncodingProfile,
        available_video_encoders: set[str],
    ) -> str:
        if not available_video_encoders:
            return profile.video_codecs[0]

        for codec in HARDWARE_ENCODER_PRIORITY:
            if codec in profile.video_codecs and codec in available_video_encoders:
                return codec

        for codec in profile.video_codecs:
            if codec in available_video_encoders:
                return codec

        raise RuntimeError(
            "No supported AV1 encoder found. "
            f"Tried: {', '.join(profile.video_codecs)}"
        )

    def _build_video_tuning_args(
        self,
        selected_video_codec: str,
        profile: EncodingProfile,
    ) -> tuple[str, ...]:
        if selected_video_codec == "libaom-av1":
            args: list[str] = ["-cpu-used:v", "4"]
            args.extend(["-row-mt:v", "1"])
            return tuple(args)

        if selected_video_codec == "av1_qsv":
            return ("-preset:v", "medium")

        if selected_video_codec == "av1_vaapi":
            return ("-rc_mode:v", "CQP")

        if profile.video_preset is None:
            return ()

        return ("-preset:v", profile.video_preset)

    def _build_video_quality_args(
        self,
        selected_video_codec: str,
        profile: EncodingProfile,
    ) -> tuple[str, ...]:
        if selected_video_codec == "av1_qsv":
            return ("-global_quality:v", str(profile.video_crf))

        if selected_video_codec == "av1_vaapi":
            return ("-qp:v", str(profile.video_crf))

        return ("-crf:v", str(profile.video_crf))

    def _build_encoder_input_args(
        self,
        selected_video_codec: str,
        probe_result: MediaProbeResult,
    ) -> tuple[str, ...]:
        if selected_video_codec == "av1_qsv":
            primary_video = probe_result.video_streams[0]
            decoder_name = QSV_DECODER_BY_CODEC.get(primary_video.codec)
            decoder_args: tuple[str, ...] = ()
            if decoder_name is not None:
                decoder_args = (
                    "-hwaccel",
                    "qsv",
                    "-hwaccel_output_format",
                    "qsv",
                    "-c:v",
                    decoder_name,
                )
            return (
                "-init_hw_device",
                f"qsv=hw:{self.qsv_device_path}",
                "-filter_hw_device",
                "hw",
                *decoder_args,
            )
        if selected_video_codec == "av1_vaapi":
            return (
                "-vaapi_device",
                self.qsv_device_path,
            )
        return ()

    def _build_video_filter(
        self,
        selected_video_codec: str,
        probe_result: MediaProbeResult,
        scale_height: int,
    ) -> str:
        scaled_width, scaled_height = self._resolve_scaled_dimensions(
            probe_result,
            scale_height,
        )
        if selected_video_codec == "av1_qsv":
            primary_video = probe_result.video_streams[0]
            decoder_name = QSV_DECODER_BY_CODEC.get(primary_video.codec)
            if decoder_name is not None:
                return f"vpp_qsv=w={scaled_width}:h={scaled_height}"
            return (
                "format=nv12,"
                "hwupload=extra_hw_frames=64,"
                f"vpp_qsv=w={scaled_width}:h={scaled_height}"
            )

        return f"scale=-2:{scale_height}"

    def _resolve_scaled_dimensions(
        self,
        probe_result: MediaProbeResult,
        scale_height: int,
    ) -> tuple[int, int]:
        primary_video = probe_result.video_streams[0]
        source_width = primary_video.width
        source_height = primary_video.height

        if source_width is None or source_height is None or source_height <= 0:
            return 1280, scale_height

        scaled_width = math.floor((source_width * scale_height) / source_height)
        if scaled_width < 2:
            scaled_width = 2
        if scaled_width % 2 != 0:
            scaled_width -= 1
        if scaled_width < 2:
            scaled_width = 2

        return scaled_width, scale_height

    def _is_hardware_encoder(self, codec_name: str) -> bool:
        return codec_name.endswith("_qsv") or codec_name.endswith("_vaapi") or codec_name.endswith("_nvenc")

    def _build_audio_codec_args(
        self,
        profile: EncodingProfile,
        audio_streams,
    ) -> tuple[str, ...]:
        if not audio_streams:
            return ()

        args: list[str] = []
        for output_audio_index, stream in enumerate(audio_streams):
            stream_specifier = f":a:{output_audio_index}"
            if stream.codec.casefold() not in RAW_AUDIO_CODECS:
                args.extend([f"-c{stream_specifier}", "copy"])
                continue

            args.extend([f"-c{stream_specifier}", profile.audio_codec])
            args.extend([f"-b{stream_specifier}", profile.audio_bitrate])
            if profile.audio_codec == "libopus":
                args.extend([f"-vbr{stream_specifier}", "on"])

        return tuple(args)

    def _build_map_args(self, probe_result: MediaProbeResult) -> tuple[str, ...]:
        map_args: list[str] = []

        main_video = next(
            (
                stream
                for stream in probe_result.video_streams
                if not stream.is_attached_picture
            ),
            None,
        )
        if main_video is None:
            raise RuntimeError("No primary video stream found for encoding plan.")

        map_args.extend(["-map", f"0:{main_video.index}"])

        if probe_result.audio_streams:
            map_args.extend(["-map", "0:a?"])

        if probe_result.subtitle_streams:
            map_args.extend(["-map", "0:s?"])
        return tuple(map_args)
