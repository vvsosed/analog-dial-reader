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

NeedlePolarity = str  # one of: "dark", "light", "auto"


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

    def save(self, path: str | Path = DEFAULT_CONFIG_PATH) -> None:
        """Write the config to ``path`` as pretty-printed JSON."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CONFIG_PATH) -> "CalibrationConfig":
        """Load a config from ``path``.

        Raises ``FileNotFoundError`` if the file does not exist.
        """
        path = Path(path)
        data = json.loads(path.read_text())
        # JSON has no tuple type; restore center as a tuple for round-trip equality.
        data["center"] = tuple(data["center"])
        return cls(**data)
