"""Rate limiter (sliding-window counter). Memory har key par O(1): do chhote counters, timestamps ki list nahi.

Sirf manzoor hui requests gini jati hain: hamla karne wala rok lagne ke baad bhi bhejta rahe to uski rok barhti nahi,
aur seedha banda (jo ruk gaya) apni baari jaldi pa leta hai. Limiter ek process ke andar hai (neeche docs mein sach likha hai).
"""
from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Decision:
    allowed: bool
    retry_after: int  # seconds, 0 jab allowed ho
    remaining: int
    limit: int


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = 20_000) -> None:
        self._clock = clock
        self._max_keys = max(1, max_keys)
        self._lock = threading.Lock()
        # key -> [window_start, count_in_window, count_in_previous_window, window_seconds]
        self._state: "OrderedDict[str, list[float]]" = OrderedDict()

    def hit(self, key: str, limit: int, window: float) -> Decision:
        if limit <= 0 or window <= 0:
            return Decision(False, 1, 0, max(0, limit))
        now = self._clock()
        with self._lock:
            st = self._state.get(key)
            if st is None or st[3] != window:
                st = [now, 0.0, 0.0, window]
                self._state[key] = st
            else:
                self._state.move_to_end(key)
            self._roll(st, now, window)
            elapsed = now - st[0]
            estimated = st[2] * (1.0 - elapsed / window) + st[1]
            if estimated + 1 > limit:
                wait = max(1, math.ceil(window - elapsed))
                return Decision(False, wait, 0, limit)
            st[1] += 1
            remaining = max(0, int(limit - (st[2] * (1.0 - elapsed / window) + st[1])))
            self._trim(now)
            return Decision(True, 0, remaining, limit)

    @staticmethod
    def _roll(st: list[float], now: float, window: float) -> None:
        passed = now - st[0]
        if passed >= 2 * window:  # purani sari history khatam
            st[0], st[1], st[2] = now, 0.0, 0.0
        elif passed >= window:
            st[0] += window
            st[2], st[1] = st[1], 0.0

    def _trim(self, now: float) -> None:
        """Nakli keys se memory na bhare: pehle expired hataye, phir sab se purani."""
        if len(self._state) <= self._max_keys:
            return
        for k in [k for k, v in self._state.items() if now - v[0] >= 2 * v[3]]:
            del self._state[k]
        while len(self._state) > self._max_keys:
            self._state.popitem(last=False)

    def size(self) -> int:
        with self._lock:
            return len(self._state)
