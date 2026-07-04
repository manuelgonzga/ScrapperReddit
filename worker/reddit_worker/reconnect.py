def next_backoff_seconds(current: float, max_backoff: float = 60.0) -> float:
    return min(current * 2, max_backoff) if current > 0 else 1.0
