"""Pydantic request/response models for the HTTP API.

These are the wire contract; they convert to and from the dataclasses in
``config.py`` and ``server/state.py`` (the in-process contract).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..config import CalibrationConfig
from .state import Reading

Polarity = Literal["dark", "light", "auto"]


class ConfigSchema(BaseModel):
    """The full calibration config as JSON (``center`` serialises as ``[x, y]``)."""

    center: tuple[int, int]
    radius: int = Field(gt=0)
    inner_radius: int = Field(ge=0)
    min_angle: float
    max_angle: float
    min_value: float
    max_value: float
    sweep_clockwise: bool
    device_index: int = Field(ge=0, default=2)
    needle_polarity: Polarity = "auto"
    smoothing_window: int = Field(ge=1, default=5)

    @classmethod
    def from_config(cls, config: CalibrationConfig) -> "ConfigSchema":
        return cls(
            center=config.center,
            radius=config.radius,
            inner_radius=config.inner_radius,
            min_angle=config.min_angle,
            max_angle=config.max_angle,
            min_value=config.min_value,
            max_value=config.max_value,
            sweep_clockwise=config.sweep_clockwise,
            device_index=config.device_index,
            needle_polarity=config.needle_polarity,
            smoothing_window=config.smoothing_window,
        )

    def to_config(self) -> CalibrationConfig:
        return CalibrationConfig(
            center=(int(self.center[0]), int(self.center[1])),
            radius=self.radius,
            inner_radius=self.inner_radius,
            min_angle=self.min_angle,
            max_angle=self.max_angle,
            min_value=self.min_value,
            max_value=self.max_value,
            sweep_clockwise=self.sweep_clockwise,
            device_index=self.device_index,
            needle_polarity=self.needle_polarity,
            smoothing_window=self.smoothing_window,
        )


class ConfigUpdate(BaseModel):
    """A partial config update; only the supplied fields are changed."""

    center: tuple[int, int] | None = None
    radius: int | None = Field(default=None, gt=0)
    inner_radius: int | None = Field(default=None, ge=0)
    min_angle: float | None = None
    max_angle: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    sweep_clockwise: bool | None = None
    device_index: int | None = Field(default=None, ge=0)
    needle_polarity: Polarity | None = None
    smoothing_window: int | None = Field(default=None, ge=1)

    def apply_to(self, config: CalibrationConfig) -> CalibrationConfig:
        """Return a new config with the supplied fields overlaid on ``config``."""
        from dataclasses import replace

        changes = self.model_dump(exclude_none=True)
        if "center" in changes:
            cx, cy = changes["center"]
            changes["center"] = (int(cx), int(cy))
        return replace(config, **changes)


class CalibratePointsRequest(BaseModel):
    """Three clicked points (native frame pixels) plus the calibration form."""

    center: tuple[int, int]
    min_tick: tuple[int, int]
    max_tick: tuple[int, int]
    min_value: float
    max_value: float
    inner_radius: int | None = Field(default=None, ge=0)
    sweep_clockwise: bool = True
    device_index: int = Field(ge=0, default=2)
    needle_polarity: Polarity = "auto"
    smoothing_window: int = Field(ge=1, default=5)


class ReadingSchema(BaseModel):
    """The latest gauge reading."""

    value: float | None
    angle: float | None
    confidence: float | None
    stale: bool
    timestamp: float
    frame_seq: int

    @classmethod
    def from_reading(cls, reading: Reading) -> "ReadingSchema":
        return cls(
            value=reading.value,
            angle=reading.angle,
            confidence=reading.confidence,
            stale=reading.stale,
            timestamp=reading.timestamp,
            frame_seq=reading.frame_seq,
        )


class HealthSchema(BaseModel):
    camera_open: bool
    config_loaded: bool
    fps: float
    frame_shape: tuple[int, int] | None = None
