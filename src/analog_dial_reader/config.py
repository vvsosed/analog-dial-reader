"""Calibration configuration: the persisted description of a gauge.

A ``CalibrationConfig`` is produced once by the interactive calibration tool and
then reused by the live reader. It is stored as human-readable JSON.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

# Default location for the calibration file, relative to the working directory.
DEFAULT_CONFIG_PATH = Path("config/calibration.json")

NeedlePolarity = str  # one of NEEDLE_POLARITIES
NEEDLE_POLARITIES: tuple[str, ...] = ("dark", "light", "auto")


class ConfigError(ValueError):
    """Raised for a calibration that cannot describe a readable gauge, or a
    calibration file that cannot be parsed into one."""


@dataclass
class CalibrationConfig:
    """Everything needed to turn a camera frame into a gauge reading.

    Angles are in degrees in the standard math convention (0 = +x axis, counter
    clockwise positive), as produced by ``atan2(-(y - cy), x - cx)``.
    """

    center: tuple[int, int]
    radius: int
    inner_radius: int
    min_angle: float
    max_angle: float
    min_value: float
    max_value: float
    sweep_clockwise: bool
    device_index: int = 2
    needle_polarity: NeedlePolarity = "auto"
    smoothing_window: int = 5

    def __post_init__(self) -> None:
        """Reject values that cannot describe a readable gauge.

        This runs on every construction path -- calibration from points, a
        partial update via ``dataclasses.replace``, and ``load()`` -- so an
        unusable config is refused before it can be saved or reach the detector.
        """
        if self.radius <= 0:
            raise ConfigError(
                f"radius must be positive, got {self.radius!r} "
                "(do the center and tick points coincide?)"
            )
        if not 0 <= self.inner_radius < self.radius:
            raise ConfigError(
                f"inner_radius must be at least 0 and smaller than radius "
                f"({self.radius!r}), got {self.inner_radius!r}"
            )
        if self.needle_polarity not in NEEDLE_POLARITIES:
            raise ConfigError(
                f"needle_polarity must be one of {', '.join(NEEDLE_POLARITIES)}, "
                f"got {self.needle_polarity!r}"
            )
        if self.smoothing_window < 1:
            raise ConfigError(
                f"smoothing_window must be at least 1, got {self.smoothing_window!r}"
            )
        if self.device_index < 0:
            raise ConfigError(
                f"device_index must not be negative, got {self.device_index!r}"
            )

    def save(self, path: str | Path = DEFAULT_CONFIG_PATH) -> None:
        """Write the config to ``path`` as pretty-printed JSON."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CONFIG_PATH) -> "CalibrationConfig":
        """Load a config from ``path``.

        Raises ``FileNotFoundError`` if the file does not exist, and
        ``ConfigError`` if it exists but does not hold a usable calibration
        (not JSON, missing/unknown fields, wrong types, or invalid values).
        """
        path = Path(path)
        try:
            data = json.loads(path.read_text())
            # JSON has no tuple type; restore center as a tuple for round-trip equality.
            data["center"] = tuple(data["center"])
            return cls(**data)
        except ConfigError as exc:
            raise ConfigError(f"{path}: {exc}") from exc
        except (ValueError, TypeError, KeyError) as exc:
            raise ConfigError(f"{path}: not a valid calibration file ({exc})") from exc
