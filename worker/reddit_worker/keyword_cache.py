import time


class KeywordCache:
    def __init__(self, fetch_fn, refresh_interval_seconds: int = 60, time_fn=time.monotonic):
        self._fetch_fn = fetch_fn
        self._refresh_interval = refresh_interval_seconds
        self._time_fn = time_fn
        self._keywords: list[dict] = []
        self._last_refresh: float = float("-inf")

    def get(self) -> list[dict]:
        now = self._time_fn()
        if now - self._last_refresh >= self._refresh_interval:
            self._keywords = self._fetch_fn()
            self._last_refresh = now
        return self._keywords
