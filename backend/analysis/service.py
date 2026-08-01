"""Read-only analysis of unplayed Jellyfin titles."""

from __future__ import annotations

from collections import defaultdict

from database.manager import DatabaseManager
from filesystem import FileSystemService
from jellyfin import JellyfinLibraryKind, JellyfinLibraryService

from .models import UnplayedTitle


class MediaAnalysisService:
    """Combine Jellyfin metadata, playback history, and filesystem sizes."""

    def __init__(
        self,
        playback_manager: DatabaseManager,
        library_service: JellyfinLibraryService,
        filesystem_service: FileSystemService,
    ) -> None:
        self.playback_manager = playback_manager
        self.library_service = library_service
        self.filesystem_service = filesystem_service

    def get_unplayed_titles(self) -> list[UnplayedTitle]:
        results: list[UnplayedTitle] = []

        for library in self.library_service.list_libraries():
            if library.kind is JellyfinLibraryKind.OTHER:
                continue

            library_items = self.library_service.list_library_items_with_series_context(
                library.name
            )
            library_titles = self.library_service.list_library_titles(library.name)
            playback_item_map: dict[str, object] = {}

            for item in library_items:
                for lookup_key in self._get_playback_lookup_keys(item):
                    playback_item_map[lookup_key] = item

            activity_by_item = self.playback_manager.get_item_activity(
                list(playback_item_map.keys())
            )
            played_title_ids = self._collect_played_title_ids(activity_by_item, playback_item_map)

            for title in library_titles:
                if title.item_id in played_title_ids:
                    continue

                results.append(
                    UnplayedTitle(
                        library_name=title.library_name,
                        library_kind=title.library_kind,
                        title_name=title.name,
                        title_path=title.path,
                        size_bytes=self.filesystem_service.get_path_size(title.path),
                    )
                )

        return results

    def get_top_unplayed_titles_by_library(
        self,
        limit: int = 10,
    ) -> dict[str, list[UnplayedTitle]]:
        grouped_titles: dict[str, list[UnplayedTitle]] = defaultdict(list)

        for title in self.get_unplayed_titles():
            grouped_titles[title.library_name].append(title)

        return {
            library_name: sorted(
                titles,
                key=lambda title: title.size_bytes,
                reverse=True,
            )[:limit]
            for library_name, titles in sorted(grouped_titles.items())
        }

    def get_unplayed_titles_for_library(
        self,
        library_name: str,
    ) -> list[UnplayedTitle]:
        library = self.library_service.get_library_by_name(library_name)
        if library is None:
            raise ValueError(f"Library not found: {library_name}")

        if library.kind is JellyfinLibraryKind.OTHER:
            return []

        library_items = self.library_service.list_library_items_with_series_context(
            library.name
        )
        library_titles = self.library_service.list_library_titles(library.name)
        playback_item_map: dict[str, object] = {}

        for item in library_items:
            for lookup_key in self._get_playback_lookup_keys(item):
                playback_item_map[lookup_key] = item

        activity_by_item = self.playback_manager.get_item_activity(
            list(playback_item_map.keys())
        )
        played_title_ids = self._collect_played_title_ids(
            activity_by_item,
            playback_item_map,
        )

        results = [
            UnplayedTitle(
                library_name=title.library_name,
                library_kind=title.library_kind,
                title_name=title.name,
                title_path=title.path,
                size_bytes=self.filesystem_service.get_path_size(title.path),
            )
            for title in library_titles
            if title.item_id not in played_title_ids
        ]

        return sorted(
            results,
            key=lambda title: title.size_bytes,
            reverse=True,
        )

    def _collect_played_title_ids(
        self,
        activity_by_item: dict[str, object],
        playback_item_map: dict[str, object],
    ) -> set[str]:
        played_title_ids: set[str] = set()

        for lookup_key in activity_by_item:
            item = playback_item_map.get(lookup_key)
            if item is None:
                continue

            if item.series_id:
                played_title_ids.add(item.series_id)
                continue

            if item.item_type.endswith(".Series") or item.item_type.endswith(".Movie"):
                played_title_ids.add(item.id)

        return played_title_ids

    def _get_playback_lookup_keys(self, item) -> list[str]:
        keys: list[str] = []
        if item.presentation_unique_key:
            keys.append(item.presentation_unique_key)

        normalized_item_id = item.id.replace("-", "").lower()
        if normalized_item_id not in keys:
            keys.append(normalized_item_id)

        return keys
