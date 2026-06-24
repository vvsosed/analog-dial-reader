"""GaugeModel: map a needle angle to the gauge's value.

The model is a pure function of the needle angle. It knows the angles of the min
and max ticks, the value range, and the sweep direction, and linearly
interpolates between them along the gauge's arc.

Angles are in degrees, math convention (0 = east, counter-clockwise positive).
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import CalibrationConfig


@dataclass
class GaugeModel:
    min_angle: float
    max_angle: float
    min_value: float
    max_value: float
    sweep_clockwise: bool

    @classmethod
    def from_config(cls, config: CalibrationConfig) -> "GaugeModel":
        return cls(
            min_angle=config.min_angle,
            max_angle=config.max_angle,
            min_value=config.min_value,
            max_value=config.max_value,
            sweep_clockwise=config.sweep_clockwise,
        )

    def _fraction(self, angle: float) -> float:
        """Fraction (0..1) of the way along the sweep arc from min to max.

        Angles outside the live arc fall in the dead zone; they are clamped to
        whichever end of the arc they are nearer to.
        """
        if self.sweep_clockwise:
            # Clockwise = decreasing math angle, so travel is measured downward.
            swept = (self.min_angle - angle) % 360.0
            total = (self.min_angle - self.max_angle) % 360.0
        else:
            swept = (angle - self.min_angle) % 360.0
            total = (self.max_angle - self.min_angle) % 360.0

        if total == 0.0:
            total = 360.0  # full-circle gauge

        if swept <= total:
            return swept / total

        # Dead zone: between the max tick and the min tick the "short way" round.
        # Clamp to the nearer end (max side first half, min side second half).
        dead_zone_midpoint = (total + 360.0) / 2.0
        return 1.0 if swept < dead_zone_midpoint else 0.0

    def value(self, angle: float) -> float:
        """Return the gauge value for a needle pointing at ``angle`` degrees."""
        fraction = self._fraction(angle)
        return self.min_value + fraction * (self.max_value - self.min_value)
