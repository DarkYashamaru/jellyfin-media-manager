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
    )
