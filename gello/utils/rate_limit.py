import time
from typing import Callable, Optional

import numpy as np


class JointRateLimiter:
    """Cap how fast commanded joint positions may move.

    Each call moves the command from the previous *sent* command toward the target by at most
    ``max_vel * dt`` per joint, where ``dt`` is the real time since the last call, capped at
    ``max_dt`` so a stall cannot bank a large step. The first call starts from the measured pose
    with ``dt = 0``, so it commands the robot where it already is. Targets are clipped to
    ``limits`` first, so the reference never winds up past a joint limit.
    """

    def __init__(
        self,
        max_vel: float,
        get_measured: Callable[[], np.ndarray],
        limits: Optional[np.ndarray] = None,
        max_dt: float = 0.1,
    ):
        assert max_vel > 0, f"max_vel must be positive, got {max_vel}"
        self.max_vel = max_vel
        self._get_measured = get_measured
        self._limits = None if limits is None else np.asarray(limits, dtype=float)
        self._max_dt = max_dt
        self._last_cmd: Optional[np.ndarray] = None
        self._last_time: Optional[float] = None

    def __call__(self, target: np.ndarray) -> np.ndarray:
        target = np.asarray(target, dtype=float).copy()
        if self._limits is not None:
            target = np.clip(target, self._limits[:, 0], self._limits[:, 1])
        now = time.monotonic()
        if self._last_cmd is None or self._last_time is None:
            prev = np.asarray(self._get_measured(), dtype=float).copy()
            dt = 0.0
        else:
            prev = self._last_cmd
            dt = min(now - self._last_time, self._max_dt)
        max_step = self.max_vel * dt
        cmd = prev + np.clip(target - prev, -max_step, max_step)
        self._last_cmd = cmd
        self._last_time = now
        return cmd
