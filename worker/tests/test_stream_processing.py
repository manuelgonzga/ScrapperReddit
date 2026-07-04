from reddit_worker.stream_processing import handle_item


def test_handle_item_returns_hit_when_score_above_threshold():
    keywords = [{"id": 1, "user_id": 10, "text": "React", "threshold": 60}]

    def fake_classify(text, keyword):
        return {"score": 85, "reply": "Hola"}

    hits = handle_item("necesito programador React", "https://reddit.com/x", "forhire", keywords, fake_classify)

    assert hits == [{
        "keyword_id": 1,
        "user_id": 10,
        "post_url": "https://reddit.com/x",
        "subreddit": "forhire",
        "original_text": "necesito programador React",
        "score": 85,
        "suggested_reply": "Hola",
    }]


def test_handle_item_skips_when_score_below_threshold():
    keywords = [{"id": 1, "user_id": 10, "text": "React", "threshold": 60}]

    def fake_classify(text, keyword):
        return {"score": 30, "reply": None}

    hits = handle_item("solo curioseando sobre React", "https://reddit.com/x", "forhire", keywords, fake_classify)

    assert hits == []


def test_handle_item_returns_empty_when_no_keyword_matches():
    keywords = [{"id": 1, "user_id": 10, "text": "React", "threshold": 60}]

    def fake_classify(text, keyword):
        raise AssertionError("classify_fn should not be called when there is no keyword match")

    hits = handle_item("hablemos de cocina", "https://reddit.com/x", "food", keywords, fake_classify)

    assert hits == []
