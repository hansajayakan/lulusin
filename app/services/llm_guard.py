"""Pengaman pemanggilan LLM: retry backoff, circuit breaker, dan pembatas laju per pengguna.

State disimpan di memori proses (aplikasi berjalan dengan satu worker uvicorn). Bila kelak dijalankan
dengan beberapa worker, setiap worker memiliki state sendiri; perilaku tetap aman, hanya kurang presisi.
"""
import random
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

import httpx

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class LLMUnavailable(Exception):
    """LLM tidak dapat dipakai saat ini (kuota habis/gangguan); pemanggil harus beralih ke jawaban lokal."""


class CircuitBreaker:
    def __init__(self, fail_threshold: int = 3, fail_cooldown_s: float = 60.0, quota_cooldown_s: float = 120.0):
        self.fail_threshold = fail_threshold
        self.fail_cooldown_s = fail_cooldown_s
        self.quota_cooldown_s = quota_cooldown_s
        self._failures = 0
        self._open_until = 0.0

    def is_open(self) -> bool:
        return time.monotonic() < self._open_until

    def remaining_s(self) -> float:
        return max(0.0, self._open_until - time.monotonic())

    def record_success(self) -> None:
        self._failures = 0
        self._open_until = 0.0

    def record_failure(self, quota: bool = False, retry_after_s: Optional[float] = None) -> None:
        if quota:  # kuota habis: tidak ada gunanya mencoba lagi sebelum jendela kuota pulih
            cooldown = max(self.quota_cooldown_s, min(retry_after_s or 0.0, 600.0))
            self._open_until = time.monotonic() + cooldown
            return
        self._failures += 1
        if self._failures >= self.fail_threshold:
            self._open_until = time.monotonic() + self.fail_cooldown_s
            self._failures = 0


class RateLimiter:
    """Jendela geser: maksimal `limit` permintaan per `window_s` detik untuk setiap kunci (id pengguna)."""

    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit = limit
        self.window_s = window_s
        self._hits: Dict[int, Deque[float]] = defaultdict(deque)

    def check(self, key: int) -> float:
        """Mengembalikan 0 bila diizinkan (dan mencatatnya), atau detik tunggu bila melebihi batas."""
        if self.limit <= 0:
            return 0.0
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] >= self.window_s:
            q.popleft()
        if len(q) >= self.limit:
            return max(1.0, self.window_s - (now - q[0]))
        q.append(now)
        if len(self._hits) > 5000:  # cegah pertumbuhan tak terbatas
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window_s]:
                self._hits.pop(k, None)
        return 0.0


def retry_after_seconds(resp: httpx.Response) -> Optional[float]:
    try:
        return float(resp.headers.get("retry-after", ""))
    except ValueError:
        return None


def backoff_delay(attempt: int, base_s: float, retry_after_s: Optional[float], cap_s: float = 8.0) -> float:
    if retry_after_s is not None:
        return min(retry_after_s, cap_s)
    return min(base_s * (2 ** attempt) + random.uniform(0, 0.3), cap_s)
