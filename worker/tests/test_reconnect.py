from reddit_worker.reconnect import next_backoff_seconds


def test_first_backoff_is_one_second():
    assert next_backoff_seconds(0) == 1.0


def test_backoff_doubles():
    assert next_backoff_seconds(1.0) == 2.0
    assert next_backoff_seconds(2.0) == 4.0


def test_backoff_caps_at_max():
    assert next_backoff_seconds(50.0, max_backoff=60.0) == 60.0
    assert next_backoff_seconds(60.0, max_backoff=60.0) == 60.0
