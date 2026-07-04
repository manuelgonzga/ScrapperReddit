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

RETRY_DELAY_SECONDS = 1.0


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
    submission_stream = subreddit.stream.submissions(pause_after=0, skip_existing=True)
    comment_stream = subreddit.stream.comments(pause_after=0, skip_existing=True)

    backoff = 0.0
    while True:
        try:
            for item in submission_stream:
                if item is None:
                    break
                _process_item(item, keyword_cache, model, SessionLocal, config)
                backoff = 0.0
            for item in comment_stream:
                if item is None:
                    break
                _process_item(item, keyword_cache, model, SessionLocal, config)
                backoff = 0.0
        except Exception as exc:
            backoff = next_backoff_seconds(backoff)
            print(f"[worker] stream error: {exc}. Reconnecting in {backoff}s")
            time.sleep(backoff)


def _classify_with_retry(text, keyword, model):
    for attempt in range(2):
        try:
            return classify_intent(text, keyword, model)
        except IntentClassificationError as exc:
            if attempt == 0:
                time.sleep(RETRY_DELAY_SECONDS)
                continue
            print(f"[worker] classification failed after retry: {exc}")
            return {"score": 0, "reply": None}


def _send_with_retry(send_fn, *args) -> bool:
    if send_fn(*args):
        return True
    time.sleep(RETRY_DELAY_SECONDS)
    return send_fn(*args)


def _process_item(item, keyword_cache, model, SessionLocal, config) -> None:
    text = extract_item_text(item)
    url = extract_item_url(item)
    subreddit_name = extract_subreddit(item)
    keywords = keyword_cache.get()

    def classify_fn(text, keyword):
        return _classify_with_retry(text, keyword, model)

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
                    sent = _send_with_retry(send_discord, channel["target"], hit, requests.post)
                elif channel["type"] == "telegram":
                    sent = _send_with_retry(send_telegram, config.telegram_bot_token, channel["target"], hit, requests.post)
                all_sent = all_sent and sent
            mark_notified(session, row.id, all_sent)
    finally:
        session.close()


if __name__ == "__main__":
    run()
