from reddit_worker.keyword_cache import KeywordCache


def test_get_fetches_on_first_call():
    calls = []

    def fetch():
        calls.append(1)
        return [{"id": 1, "text": "React"}]

    clock = {"t": 0.0}
    cache = KeywordCache(fetch, refresh_interval_seconds=60, time_fn=lambda: clock["t"])

    result = cache.get()

    assert result == [{"id": 1, "text": "React"}]
    assert len(calls) == 1


def test_get_does_not_refetch_before_interval_elapses():
    calls = []

    def fetch():
        calls.append(1)
        return [{"id": 1, "text": "React"}]

    clock = {"t": 0.0}
    cache = KeywordCache(fetch, refresh_interval_seconds=60, time_fn=lambda: clock["t"])

    cache.get()
    clock["t"] = 30.0
    cache.get()

    assert len(calls) == 1


def test_get_refetches_after_interval_elapses():
    calls = []

    def fetch():
        calls.append(1)
        return [{"id": len(calls), "text": "React"}]

    clock = {"t": 0.0}
    cache = KeywordCache(fetch, refresh_interval_seconds=60, time_fn=lambda: clock["t"])

    cache.get()
    clock["t"] = 61.0
    cache.get()

    assert len(calls) == 2
