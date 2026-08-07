from __future__ import annotations

from collections import deque

import numpy as np


class RingBufferOverflow(Exception):
    pass


class RingBuffer:
    """Bounded PCM frame buffer. On overflow drops oldest frames (explicit policy)."""

    def __init__(self, capacity_frames: int) -> None:
        if capacity_frames < 1:
            raise ValueError("capacity_frames must be >= 1")
        self.capacity = capacity_frames
        self._frames: deque[np.ndarray] = deque()
        self.overflows = 0

    def __len__(self) -> int:
        return len(self._frames)

    def push(self, frame: np.ndarray) -> bool:
        """Push a copy of frame. Returns False if an overflow drop occurred."""
        overflowed = False
        while len(self._frames) >= self.capacity:
            self._frames.popleft()
            self.overflows += 1
            overflowed = True
        self._frames.append(np.array(frame, copy=True))
        return not overflowed

    def pop(self) -> np.ndarray | None:
        if not self._frames:
            return None
        return self._frames.popleft()

    def drain(self) -> list[np.ndarray]:
        items = list(self._frames)
        self._frames.clear()
        return items

    def clear(self) -> None:
        self._frames.clear()
