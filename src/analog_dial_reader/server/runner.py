"""Entry point for ``dial-reader serve``: build the app and run uvicorn."""

from __future__ import annotations

from pathlib import Path

from ..config import DEFAULT_CONFIG_PATH


def serve(
    *,
    config: str | Path = DEFAULT_CONFIG_PATH,
    host: str = "127.0.0.1",
    port: int = 8000,
    device: int | None = None,
    mqtt_enabled: bool = True,
    mqtt_host: str = "localhost",
    mqtt_port: int = 1883,
    mqtt_topic: str = "vacuum-pump/dial-reader/reading",
    mqtt_interval: float = 1.0,
) -> None:
    """Run the headless backend + web UI.

    Starts even when no calibration file exists yet, so the gauge can be
    calibrated from the browser; ``/api/config`` returns 404 until then.
    """
    import uvicorn

    from .app_factory import create_app

    app = create_app(
        config_path=config,
        device_override=device,
        mqtt_enabled=mqtt_enabled,
        mqtt_host=mqtt_host,
        mqtt_port=mqtt_port,
        mqtt_topic=mqtt_topic,
        mqtt_interval=mqtt_interval,
    )
    uvicorn.run(app, host=host, port=port)
