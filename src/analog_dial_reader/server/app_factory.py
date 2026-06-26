"""Assemble the FastAPI application: wire shared state, routes, and frontend."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..config import DEFAULT_CONFIG_PATH
from .capture import CaptureWorker
from .routes import router
from .state import ConfigStore, GaugeState

_STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    *,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    device_override: int | None = None,
    gauge_state: GaugeState | None = None,
    config_store: ConfigStore | None = None,
    worker: object | None = None,
) -> FastAPI:
    """Build the app. The state/store/worker are injectable for testing so a
    fake (cameraless) worker and a pre-seeded state can be supplied."""
    state = gauge_state or GaugeState()
    store = config_store or ConfigStore.from_path(config_path)
    cap = worker or CaptureWorker(state, store, device_override=device_override)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cap.start()
        try:
            yield
        finally:
            cap.stop()

    app = FastAPI(title="analog-dial-reader", lifespan=lifespan)
    app.state.gauge_state = state
    app.state.config_store = store
    app.state.worker = cap

    app.include_router(router)

    if _STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(_STATIC_DIR / "index.html")

    return app
