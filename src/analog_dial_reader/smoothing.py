"""Temporal smoothing of gauge readings.

A running median over a small window suppresses the per-frame jitter of the
detector while rejecting the occasional single-frame outlier.
"""

from __future__ import annotations

import statistics
from collections import deque


class ReadingSmoother:
    def __init__(self, window: int = 5) -> None:
        self._buffer: deque[float] = deque(maxlen=max(1, window))

    def update(self, value: float) -> float:
        """Add ``value`` and return the median of the current window."""
        self._buffer.append(value)
        return statistics.median(self._buffer)
