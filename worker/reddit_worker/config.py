import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Config:
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str
    database_url: str
    gemini_api_key: str
    telegram_bot_token: str


def load_config() -> Config:
    load_dotenv()
    return Config(
        reddit_client_id=_require_env("REDDIT_CLIENT_ID"),
        reddit_client_secret=_require_env("REDDIT_CLIENT_SECRET"),
        reddit_user_agent=_require_env("REDDIT_USER_AGENT"),
        database_url=_require_env("DATABASE_URL"),
        gemini_api_key=_require_env("GEMINI_API_KEY"),
        telegram_bot_token=_require_env("TELEGRAM_BOT_TOKEN"),
    )


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value
