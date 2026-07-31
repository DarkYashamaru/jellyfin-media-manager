from __future__ import annotations

from config import load_app_config
from database.manager import DatabaseManager
from jellyfin import JellyfinLibraryService, JellyfinManager


def main() -> int:
    app_config = load_app_config()
    playback_manager = DatabaseManager(app_config.playback_reporting_db_path)
    jellyfin_manager = JellyfinManager(app_config.jellyfin_db_path)
    library_service = JellyfinLibraryService(
        manager=jellyfin_manager,
        root_path=app_config.jellyfin_root_path,
    )

    try:
        playback_info = playback_manager.test_connection()
        jellyfin_info = jellyfin_manager.test_connection()
        library_info = library_service.summary()
    except FileNotFoundError as exc:
        print(exc)
        return 1
    except Exception as exc:
        print(f"Failed to load Jellyfin data: {exc}")
        return 1
    finally:
        playback_manager.close()
        jellyfin_manager.close()

    print("Playback reporting connection successful.")
    print(f"Playback reporting DB: {playback_info['database_path']}")
    print(f"SQLite version: {playback_info['sqlite_version']}")
    print("Playback reporting tables:")
    for table_name in playback_info["tables"]:
        print(f"  - {table_name}")
    print()
    print("Jellyfin metadata connection successful.")
    print(f"Jellyfin metadata DB: {jellyfin_info['database_path']}")
    print(f"SQLite version: {jellyfin_info['sqlite_version']}")
    print(f"Jellyfin root path: {library_info['root_path']}")
    print(f"Jellyfin root exists: {library_info['root_exists']}")
    print(f"Total libraries: {library_info['total_libraries']}")
    if library_info["libraries_with_missing_sources"]:
        print("Libraries with missing source paths:")
        for library_name in library_info["libraries_with_missing_sources"]:
            print(f"  - {library_name}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
