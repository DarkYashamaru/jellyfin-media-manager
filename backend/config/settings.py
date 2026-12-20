"""Environment-backed application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AppConfig:
    """Resolved application settings loaded from the environment."""

    playback_reporting_db_path: Path
    jellyfin_db_path: Path
    jellyfin_root_path: Path
    ffmpeg_path: Path
    qsv_device_path: Path
    reencode_jobs_db_path: Path
    api_host: str
    api_port: int
    frontend_dist_path: Path


def load_app_config() -> AppConfig:
    return AppConfig(
        playback_reporting_db_path=Path(
            os.getenv(
                "PLAYBACK_REPORTING_DB_PATH",
                os.getenv(
                    "JELLYFIN_DB_PATH",
                    "/var/lib/jellyfin/data/playback_reporting.db",
                ),
            )
        ),
        jellyfin_db_path=Path(
            os.getenv("JELLYFIN_METADATA_DB_PATH", "/var/lib/jellyfin/data/jellyfin.db")
        ),
        jellyfin_root_path=Path(
            os.getenv("JELLYFIN_ROOT_PATH", "/var/lib/jellyfin/root/default")
        ),
        ffmpeg_path=Path(
            os.getenv("FFMPEG_PATH", "/usr/lib/jellyfin-ffmpeg/ffmpeg")
        ),
        qsv_device_path=Path(
            os.getenv("QSV_DEVICE_PATH", "/dev/dri/renderD128")
        ),
        reencode_jobs_db_path=Path(
            os.getenv(
                "REENCODE_JOBS_DB_PATH",
                str(Path(__file__).resolve().parents[1] / "reencode_jobs.db"),
            )
        ),
        api_host=os.getenv("API_HOST", "127.0.0.1"),
        api_port=int(os.getenv("API_PORT", "6601")),
        frontend_dist_path=Path(
            os.getenv(
                "FRONTEND_DIST_PATH",
                str(Path(__file__).resolve().parents[2] / "frontend" / "dist"),
            )
        ),
    )
