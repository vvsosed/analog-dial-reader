"""V4L2 camera capture wrapper.

A thin context manager around ``cv2.VideoCapture`` using the V4L2 backend so the
rest of the application never touches OpenCV's capture API directly.
"""

from __future__ import annotations

from typing import Self

import cv2
import numpy as np


class CameraError(RuntimeError):
    """Raised when the camera cannot be opened or a frame cannot be read."""


class V4L2Camera:
    def __init__(
        self,
        device_index: int = 2,
        width: int | None = None,
        height: int | None = None,
    ) -> None:
        self.device_index = device_index
        self.width = width
        self.height = height
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> V4L2Camera:
        cap = cv2.VideoCapture(self.device_index, cv2.CAP_V4L2)
        if not cap.isOpened():
            raise CameraError(
                f"could not open V4L2 device /dev/video{self.device_index}"
            )
        if self.width is not None:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        if self.height is not None:
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self._cap = cap
        return self

    def read(self) -> np.ndarray:
        if self._cap is None:
            raise CameraError("camera is not open")
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise CameraError("failed to read a frame from the camera")
        return frame

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def __enter__(self) -> Self:
        return self.open()

    def __exit__(self, *exc_info: object) -> None:
        self.release()
