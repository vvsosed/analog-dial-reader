"""HTTP API: reading, config get/update, calibrate-from-points, video stream.

Handlers are deliberately thin -- they only read/write the shared state objects
that the capture thread owns. No handler ever touches the camera directly.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from ..config import ConfigError
from ..pipeline import config_from_points
from .capture import CaptureWorker
from .schemas import (
    CalibratePointsRequest,
    ConfigSchema,
    ConfigUpdate,
    HealthSchema,
    ReadingSchema,
)
from .state import ConfigStore, GaugeState

router = APIRouter(prefix="/api")

_BOUNDARY = b"--frame"
_STREAM_MEDIA_TYPE = "multipart/x-mixed-replace; boundary=frame"


def _state(request: Request) -> GaugeState:
    return request.app.state.gauge_state


def _store(request: Request) -> ConfigStore:
    return request.app.state.config_store


def _worker(request: Request) -> CaptureWorker:
    return request.app.state.worker


@router.get("/reading", response_model=ReadingSchema)
def get_reading(request: Request) -> ReadingSchema:
    return ReadingSchema.from_reading(_state(request).latest_reading())


@router.get("/config", response_model=ConfigSchema)
def get_config(request: Request) -> ConfigSchema:
    config = _store(request).get()
    if config is None:
        raise HTTPException(status_code=404, detail="no calibration yet")
    return ConfigSchema.from_config(config)


@router.put("/config", response_model=ConfigSchema)
def put_config(request: Request, update: ConfigUpdate) -> ConfigSchema:
    store = _store(request)
    current = store.get()
    if current is None:
        raise HTTPException(
            status_code=409, detail="no calibration to update; calibrate first"
        )
    try:
        updated = update.apply_to(current)
    except ConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.set(updated)
    _worker(request).reload_config()
    return ConfigSchema.from_config(updated)


@router.post("/calibrate", response_model=ConfigSchema)
def post_calibrate(request: Request, req: CalibratePointsRequest) -> ConfigSchema:
    try:
        config = config_from_points(
            center=req.center,
            min_tick=req.min_tick,
            max_tick=req.max_tick,
            min_value=req.min_value,
            max_value=req.max_value,
            inner_radius=req.inner_radius,
            sweep_clockwise=req.sweep_clockwise,
            device_index=req.device_index,
            needle_polarity=req.needle_polarity,
            smoothing_window=req.smoothing_window,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store = _store(request)
    store.set(config)
    _worker(request).reload_config()
    return ConfigSchema.from_config(config)


@router.get("/frame.jpg")
def get_frame(request: Request, overlay: bool = False) -> Response:
    jpeg = _state(request).latest_jpeg(overlay=overlay)
    if jpeg is None:
        raise HTTPException(status_code=503, detail="no frame available yet")
    return Response(content=jpeg, media_type="image/jpeg")


@router.get("/stream")
def get_stream(request: Request, overlay: bool = False) -> StreamingResponse:
    return StreamingResponse(
        _mjpeg(_state(request), overlay=overlay), media_type=_STREAM_MEDIA_TYPE
    )


@router.get("/health", response_model=HealthSchema)
def get_health(request: Request) -> HealthSchema:
    worker = _worker(request)
    return HealthSchema(
        camera_open=worker.camera_open,
        config_loaded=_store(request).get() is not None,
        fps=round(worker.fps, 1),
        frame_shape=_state(request).frame_shape(),
    )


def _mjpeg(state: GaugeState, *, overlay: bool):
    """Yield a multipart MJPEG stream, one part per published frame."""
    if overlay:
        state.add_overlay_viewer()
    try:
        # Emit whatever frame is already buffered so the <img> paints at once.
        first = state.latest_jpeg(overlay=overlay)
        if first is not None:
            yield _part(first)
        while True:
            jpeg = state.wait_for_frame(overlay=overlay, timeout=5.0)
            if jpeg is None:
                continue
            yield _part(jpeg)
    finally:
        if overlay:
            state.remove_overlay_viewer()


def _part(jpeg: bytes) -> bytes:
    return (
        _BOUNDARY
        + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
        + str(len(jpeg)).encode()
        + b"\r\n\r\n"
        + jpeg
        + b"\r\n"
    )
