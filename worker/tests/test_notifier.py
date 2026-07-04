from reddit_worker.notifier import send_discord, send_telegram


class FakeHttpResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def test_send_discord_returns_true_on_success():
    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        return FakeHttpResponse(204)

    hit = {"subreddit": "forhire", "score": 85, "post_url": "https://reddit.com/x", "suggested_reply": "Hola"}
    result = send_discord("https://discord.example/webhook", hit, fake_post)

    assert result is True
    assert calls[0][0] == "https://discord.example/webhook"
    assert "forhire" in calls[0][1]["content"]


def test_send_discord_returns_false_on_failure():
    def fake_post(url, json, timeout):
        return FakeHttpResponse(500)

    hit = {"subreddit": "forhire", "score": 85, "post_url": "https://reddit.com/x", "suggested_reply": None}
    result = send_discord("https://discord.example/webhook", hit, fake_post)

    assert result is False


def test_send_telegram_returns_true_on_success():
    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        return FakeHttpResponse(200)

    hit = {"subreddit": "forhire", "score": 90, "post_url": "https://reddit.com/y", "suggested_reply": "Hola de nuevo"}
    result = send_telegram("FAKE_TOKEN", "123456", hit, fake_post)

    assert result is True
    assert calls[0][0] == "https://api.telegram.org/botFAKE_TOKEN/sendMessage"
    assert calls[0][1]["chat_id"] == "123456"


def test_send_telegram_returns_false_on_failure():
    def fake_post(url, json, timeout):
        return FakeHttpResponse(403)

    hit = {"subreddit": "forhire", "score": 90, "post_url": "https://reddit.com/y", "suggested_reply": None}
    result = send_telegram("FAKE_TOKEN", "123456", hit, fake_post)

    assert result is False
