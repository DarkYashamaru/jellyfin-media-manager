"""Build an encoding plan from a probe result and a matched profile."""

from __future__ import annotations

from pathlib import Path

from .models import EncodingPlan, EncodingProfile, MediaProbeResult, StreamPlan

RAW_AUDIO_CODECS = {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "flac", "truehd"}


class EncoderPlanner:
    """Translate probe results into reusable ffmpeg encoding plans."""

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
            action=f"re-encode to {selected_video_codec} 720p",
            reason=(
                f"source video is {primary_video.codec} "
                f"{primary_video.width}x{primary_video.height}; target is AV1 at {profile.scale_height}p"
            ),
        )

        raw_audio_present = any(
            stream.codec.casefold() in RAW_AUDIO_CODECS
            for stream in probe_result.audio_streams
        )
        if raw_audio_present:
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
        audio_codec_args = (
            self._build_audio_codec_args(profile)
            if raw_audio_present
            else ("-c:a", "copy")
        )
        subtitle_args = ("-c:s", "copy") if profile.copy_subtitles else ("-sn",)
        sample_args = (
            ("-t", str(sample_duration_seconds))
            if sample_duration_seconds is not None
            else ()
        )
        encoder_input_args = self._build_encoder_input_args(selected_video_codec)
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
            f"scale=-2:{profile.scale_height}",
            *audio_codec_args,
            *subtitle_args,
            "-c:t",
            "copy",
            "-map_chapters",
            "0",
            str(output_path),
        )

    def _build_output_path(
        self,
        input_path: Path,
        output_path: Path | str | None,
        output_directory: Path | str | None,
        sample_duration_seconds: int | None,
    ) -> Path:
        if output_path is not None:
            return Path(output_path)

        if output_directory is None:
            base_directory = input_path.parent
        else:
            base_directory = Path(output_directory)

        suffix = "sample" if sample_duration_seconds is not None else "full"
        return base_directory / f"{input_path.stem}.av1-720p.{suffix}.mkv"

    def _select_video_codec(
        self,
        profile: EncodingProfile,
        available_video_encoders: set[str],
    ) -> str:
        if not available_video_encoders:
            return profile.video_codecs[0]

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
            return ("-preset:v", "medium", "-look_ahead:v", "1")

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

    def _build_encoder_input_args(self, selected_video_codec: str) -> tuple[str, ...]:
        if selected_video_codec == "av1_vaapi":
            return (
                "-vaapi_device",
                "/dev/dri/renderD128",
            )
        return ()

    def _is_hardware_encoder(self, codec_name: str) -> bool:
        return codec_name.endswith("_qsv") or codec_name.endswith("_vaapi") or codec_name.endswith("_nvenc")

    def _build_audio_codec_args(self, profile: EncodingProfile) -> tuple[str, ...]:
        if profile.audio_codec == "libopus":
            return (
                "-c:a",
                profile.audio_codec,
                "-b:a",
                profile.audio_bitrate,
                "-vbr",
                "on",
            )

        return (
            "-c:a",
            profile.audio_codec,
            "-b:a",
            profile.audio_bitrate,
        )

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

        map_args.extend(["-map", "0:t?"])
        return tuple(map_args)
