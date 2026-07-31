"""Library discovery using jellyfin.db and virtual library files."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

from config import load_app_config

from .manager import JellyfinManager
from .models import JellyfinLibrary

DEFAULT_JELLYFIN_ROOT_PATH = load_app_config().jellyfin_root_path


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
