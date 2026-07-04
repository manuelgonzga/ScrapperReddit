import time

import praw
import requests
import google.generativeai as genai
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .ai_client import classify_intent, IntentClassificationError
from .config import load_config
from .keyword_cache import KeywordCache
from .notifier import send_discord, send_telegram
from .reconnect import next_backoff_seconds
from .reddit_adapter import extract_item_text, extract_item_url, extract_subreddit
from .repository import (
    get_active_keywords,
    get_active_notification_channels,
    insert_hit,
    mark_notified,
)
from .stream_processing import handle_item


def run() -> None:
    config = load_config()

    engine = create_engine(config.database_url)
    SessionLocal = sessionmaker(bind=engine)

    genai.configure(api_key=config.gemini_api_key)
    model = genai.GenerativeModel("gemini-2.5-flash")

    def fetch_keywords():
        session = SessionLocal()
        try:
            return get_active_keywords(session)
        finally:
            session.close()

    keyword_cache = KeywordCache(fetch_keywords, refresh_interval_seconds=60)

    reddit = praw.Reddit(
        client_id=config.reddit_client_id,
        client_secret=config.reddit_client_secret,
        user_agent=config.reddit_user_agent,
    )
    subreddit = reddit.subreddit("all")

    backoff = 0.0
    while True:
        try:
            for item in subreddit.stream.submissions(pause_after=0, skip_existing=True):
                if item is None:
                    continue
                _process_item(item, keyword_cache, model, SessionLocal, config)
                backoff = 0.0
        except Exception as exc:
            backoff = next_backoff_seconds(backoff)
            print(f"[worker] stream error: {exc}. Reconnecting in {backoff}s")
            time.sleep(backoff)


def _process_item(item, keyword_cache, model, SessionLocal, config) -> None:
    text = extract_item_text(item)
    url = extract_item_url(item)
    subreddit_name = extract_subreddit(item)
    keywords = keyword_cache.get()

    def classify_fn(text, keyword):
        try:
            return classify_intent(text, keyword, model)
        except IntentClassificationError as exc:
            print(f"[worker] classification failed: {exc}")
            return {"score": 0, "reply": None}

    hits = handle_item(text, url, subreddit_name, keywords, classify_fn)
    if not hits:
        return

    session = SessionLocal()
    try:
        for hit in hits:
            row = insert_hit(session, hit)
            channels = get_active_notification_channels(session, hit["user_id"])
            all_sent = bool(channels)
            for channel in channels:
                sent = False
                if channel["type"] == "discord":
                    sent = send_discord(channel["target"], hit, requests.post)
                elif channel["type"] == "telegram":
                    sent = send_telegram(config.telegram_bot_token, channel["target"], hit, requests.post)
                all_sent = all_sent and sent
            mark_notified(session, row.id, all_sent)
    finally:
        session.close()


if __name__ == "__main__":
    run()
