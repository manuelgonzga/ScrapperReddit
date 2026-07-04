import pytest

from reddit_worker.config import load_config


def test_load_config_reads_all_required_vars(monkeypatch):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "cid")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "csecret")
    monkeypatch.setenv("REDDIT_USER_AGENT", "ua")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("GEMINI_API_KEY", "gkey")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tbot")

    config = load_config()

    assert config.reddit_client_id == "cid"
    assert config.reddit_client_secret == "csecret"
    assert config.reddit_user_agent == "ua"
    assert config.database_url == "postgresql://localhost/test"
    assert config.gemini_api_key == "gkey"
    assert config.telegram_bot_token == "tbot"


def test_load_config_raises_on_missing_var(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    with pytest.raises(RuntimeError, match="REDDIT_CLIENT_ID"):
        load_config()
