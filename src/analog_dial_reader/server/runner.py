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
) -> None:
    """Run the headless backend + web UI.

    Starts even when no calibration file exists yet, so the gauge can be
    calibrated from the browser; ``/api/config`` returns 404 until then.
    """
    import uvicorn

    from .app_factory import create_app

    app = create_app(config_path=config, device_override=device)
    uvicorn.run(app, host=host, port=port)
