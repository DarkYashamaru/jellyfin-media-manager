from __future__ import annotations

from fastapi import FastAPI
import uvicorn

from config import load_app_config


def create_app() -> FastAPI:
    app = FastAPI(title="jellyfin-media-manager")

    @app.get("/api/health")
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "backend"}

    return app


app = create_app()


def main() -> int:
    app_config = load_app_config()
    uvicorn.run(app, host=app_config.api_host, port=app_config.api_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
