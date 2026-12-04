import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] > window:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


limiter = RateLimiter()


def limit_for(path: str, method: str) -> tuple[int, float]:
    if path.endswith("/auth/max") or path.endswith("/auth/dev") or path.endswith("/admin/login"):
        return 20, 60
    if method == "POST" and "/readings" in path:
        return 40, 60
    return 180, 60
