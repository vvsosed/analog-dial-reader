"""Assemble the FastAPI application: wire shared state, routes, and frontend."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..config import DEFAULT_CONFIG_PATH
from .capture import CaptureWorker
from .mqtt_publisher import MqttPublisher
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
    mqtt_publisher: object | None = None,
    mqtt_enabled: bool = True,
    mqtt_host: str = "localhost",
    mqtt_port: int = 1883,
    mqtt_topic: str = "vacuum-pump/dial-reader/reading",
    mqtt_interval: float = 1.0,
) -> FastAPI:
    """Build the app. The state/store/worker/mqtt_publisher are injectable
    for testing so a fake (cameraless) worker, a pre-seeded state, and a fake
    MQTT publisher can be supplied."""
    state = gauge_state or GaugeState()
    store = config_store or ConfigStore.from_path(config_path)
    cap = worker or CaptureWorker(state, store, device_override=device_override)
    pub = mqtt_publisher
    if pub is None and mqtt_enabled:
        pub = MqttPublisher(
            state,
            host=mqtt_host,
            port=mqtt_port,
            topic=mqtt_topic,
            interval=mqtt_interval,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cap.start()
        if pub is not None:
            pub.start()
        try:
            yield
        finally:
            if pub is not None:
                pub.stop()
            cap.stop()

    app = FastAPI(title="analog-dial-reader", lifespan=lifespan)
    app.state.gauge_state = state
    app.state.config_store = store
    app.state.worker = cap
    app.state.mqtt_publisher = pub

    app.include_router(router)

    if _STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(_STATIC_DIR / "index.html")

    return app
