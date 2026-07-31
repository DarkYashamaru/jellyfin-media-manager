from __future__ import annotations

from contextlib import suppress

from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

from config import load_app_config
from jellyfin import JellyfinLibraryService, JellyfinManager


class HealthResponse(BaseModel):
    status: str
    service: str


class LibraryResponse(BaseModel):
    id: str
    name: str
    kind: str
    collection_type: str | None
    source_paths: list[str]
    missing_source_paths: list[str]


def list_libraries() -> list[LibraryResponse]:
    app_config = load_app_config()
    manager = JellyfinManager(app_config.jellyfin_db_path)
    service = JellyfinLibraryService(
        manager=manager,
        root_path=app_config.jellyfin_root_path,
    )

    try:
        libraries = service.list_libraries()
        return [
            LibraryResponse(
                id=library.id,
                name=library.name,
                kind=library.kind.value,
                collection_type=library.collection_type,
                source_paths=[str(path) for path in library.source_paths],
                missing_source_paths=[
                    str(path) for path in library.missing_source_paths
                ],
            )
            for library in libraries
        ]
    finally:
        with suppress(Exception):
            manager.close()


def create_app() -> FastAPI:
    app = FastAPI(title="jellyfin-media-manager")

    @app.get("/api/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        return HealthResponse(status="ok", service="backend")

    @app.get("/api/libraries", response_model=list[LibraryResponse])
    async def get_libraries() -> list[LibraryResponse]:
        return list_libraries()

    return app


app = create_app()


def main() -> int:
    app_config = load_app_config()
    uvicorn.run(app, host=app_config.api_host, port=app_config.api_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
