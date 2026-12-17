"""Ek user ki ek saath kitni live streams. Har stream ek connection aur ek polling loop hai, is liye hadd zaroori hai.

Process ke andar ginti hai: kayi uvicorn workers hon to har worker ki apni hadd (docs mein likha hai).
"""
from __future__ import annotations

import threading
import uuid


class StreamLimiter:
    def __init__(self, per_user: int) -> None:
        if per_user < 1:
            raise ValueError("per_user must be at least 1")
        self._per_user = per_user
        self._counts: dict[uuid.UUID, int] = {}
        self._lock = threading.Lock()

    def try_acquire(self, user_id: uuid.UUID) -> bool:
        with self._lock:
            n = self._counts.get(user_id, 0)
            if n >= self._per_user:
                return False
            self._counts[user_id] = n + 1
            return True

    def release(self, user_id: uuid.UUID) -> None:
        with self._lock:
            n = self._counts.get(user_id, 0)
            if n <= 1:
                self._counts.pop(user_id, None)
            else:
                self._counts[user_id] = n - 1

    def lease(self, user_id: uuid.UUID) -> "Lease | None":
        """Hadd ke andar ho to ek Lease; `release()` kitni bhi dafa bulao, ginti sirf ek dafa ghat-ti hai."""
        return Lease(self, user_id) if self.try_acquire(user_id) else None

    def active(self, user_id: uuid.UUID) -> int:
        with self._lock:
            return self._counts.get(user_id, 0)


class Lease:
    """Ek stream ka hissa. Generator ke `finally` AUR response ke background task, dono release karte hain: jo pehle chale,
    kyunke client stream shuru hone se pehle chala jaye to generator ka `finally` kabhi nahi chalta."""

    def __init__(self, limiter: StreamLimiter, user_id: uuid.UUID) -> None:
        self._limiter = limiter
        self._user_id = user_id
        self._released = False
        self._lock = threading.Lock()

    def release(self) -> None:
        with self._lock:
            if self._released:
                return
            self._released = True
        self._limiter.release(self._user_id)
