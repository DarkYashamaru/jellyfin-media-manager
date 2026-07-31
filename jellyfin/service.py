"""Library discovery using jellyfin.db and virtual library files."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

from config import load_app_config

from .manager import JellyfinManager
from .models import JellyfinItem, JellyfinLibrary, JellyfinLibraryKind, JellyfinTitle

DEFAULT_JELLYFIN_ROOT_PATH = load_app_config().jellyfin_root_path


def normalize_playback_key(value: str | None) -> str | None:
    if not value:
        return None
    return value.replace("-", "").lower()


class JellyfinLibraryService:
    """Resolve Jellyfin libraries from database rows and root/default files."""

    def __init__(
        self,
        manager: JellyfinManager,
        root_path: Path | str = DEFAULT_JELLYFIN_ROOT_PATH,
    ) -> None:
        self.manager = manager
        self.root_path = Path(root_path)

    def root_exists(self) -> bool:
        return self.root_path.is_dir()

    def list_libraries(self) -> list[JellyfinLibrary]:
        libraries: list[JellyfinLibrary] = []
        for row in self.manager.get_collection_folders():
            virtual_path = Path(row["Path"]) if row["Path"] else self.root_path / row["Name"]
            source_paths = self._read_source_paths(virtual_path)
            libraries.append(
                JellyfinLibrary(
                    id=row["Id"],
                    name=row["Name"],
                    virtual_path=virtual_path,
                    collection_type=self._read_collection_type(virtual_path),
                    parent_id=row["ParentId"],
                    top_parent_id=row["TopParentId"],
                    source_paths=tuple(source_paths),
                    options_path=self._resolve_options_path(virtual_path),
                )
            )
        return libraries

    def summary(self) -> dict[str, object]:
        libraries = self.list_libraries()
        return {
            "root_path": str(self.root_path),
            "root_exists": self.root_exists(),
            "total_libraries": len(libraries),
            "libraries_with_missing_sources": [
                library.name for library in libraries if library.missing_source_paths
            ],
        }

    def get_library_by_name(self, name: str) -> JellyfinLibrary | None:
        normalized_name = name.casefold()
        for library in self.list_libraries():
            if library.name.casefold() == normalized_name:
                return library
        return None

    def list_series_shows(self, library_name: str) -> list[JellyfinItem]:
        library = self.get_library_by_name(library_name)
        if library is None:
            raise ValueError(f"Library not found: {library_name}")

        descendants = self.manager.get_library_descendants(library.id)
        shows: list[JellyfinItem] = []
        for row in descendants:
            item_type = row["Type"] or ""
            if not item_type.endswith(".Series"):
                continue

            item_path = Path(row["Path"]) if row["Path"] else None
            shows.append(
                JellyfinItem(
                    id=row["Id"],
                    name=row["Name"],
                    item_type=item_type,
                    path=item_path,
                    presentation_unique_key=normalize_playback_key(
                        row["PresentationUniqueKey"]
                    ),
                    series_presentation_unique_key=normalize_playback_key(
                        row["SeriesPresentationUniqueKey"]
                    ),
                )
            )

        return shows

    def list_library_items_with_series_context(
        self,
        library_name: str,
    ) -> list[JellyfinItem]:
        library = self.get_library_by_name(library_name)
        if library is None:
            raise ValueError(f"Library not found: {library_name}")

        rows = self.manager.get_library_items_with_series_context(library.id)
        if library.source_paths:
            rows.extend(
                self.manager.get_items_for_source_paths(list(library.source_paths))
            )

        items_by_id: dict[str, JellyfinItem] = {}
        for row in rows:
            item_type = row["Type"] or ""
            item_path = Path(row["Path"]) if row["Path"] else None
            series_id = row["SeriesId"]
            series_name = row["SeriesName"]

            if item_type.endswith(".Series"):
                series_id = row["Id"]
                series_name = row["Name"]

            items_by_id[row["Id"]] = JellyfinItem(
                id=row["Id"],
                name=row["Name"],
                item_type=item_type,
                path=item_path,
                presentation_unique_key=normalize_playback_key(
                    row["PresentationUniqueKey"]
                ),
                series_presentation_unique_key=normalize_playback_key(
                    row["SeriesPresentationUniqueKey"]
                ),
                series_id=series_id,
                series_name=series_name,
            )

        return list(items_by_id.values())

    def list_library_titles(self, library_name: str) -> list[JellyfinTitle]:
        library = self.get_library_by_name(library_name)
        if library is None:
            raise ValueError(f"Library not found: {library_name}")

        items = self.list_library_items_with_series_context(library_name)
        titles: list[JellyfinTitle] = []

        if library.kind is JellyfinLibraryKind.SERIES:
            for item in items:
                if not item.item_type.endswith(".Series"):
                    continue
                titles.append(
                    JellyfinTitle(
                        library_id=library.id,
                        library_name=library.name,
                        library_kind=library.kind,
                        item_id=item.id,
                        name=item.name,
                        path=item.path,
                    )
                )
            return titles

        if library.kind is JellyfinLibraryKind.MOVIES:
            for item in items:
                if not item.item_type.endswith(".Movie"):
                    continue
                titles.append(
                    JellyfinTitle(
                        library_id=library.id,
                        library_name=library.name,
                        library_kind=library.kind,
                        item_id=item.id,
                        name=item.name,
                        path=item.path,
                    )
                )
            return titles

        return []

    def _read_source_paths(self, virtual_path: Path) -> list[Path]:
        if not virtual_path.is_dir():
            return []

        source_paths: list[Path] = []
        for mblink_path in sorted(virtual_path.glob("*.mblink")):
            raw_value = mblink_path.read_text(encoding="utf-8").strip()
            if raw_value:
                source_paths.append(Path(raw_value))
        return source_paths

    def _read_collection_type(self, virtual_path: Path) -> str | None:
        if not virtual_path.is_dir():
            return None

        collection_markers = sorted(virtual_path.glob("*.collection"))
        if collection_markers:
            return collection_markers[0].stem

        options_path = self._resolve_options_path(virtual_path)
        if options_path is None or not options_path.is_file():
            return None

        try:
            tree = ElementTree.parse(options_path)
        except ElementTree.ParseError:
            return None

        root = tree.getroot()
        collection_type = root.findtext("CollectionType")
        return collection_type.strip() if collection_type else None

    def _resolve_options_path(self, virtual_path: Path) -> Path | None:
        options_path = virtual_path / "options.xml"
        return options_path if options_path.exists() else None
