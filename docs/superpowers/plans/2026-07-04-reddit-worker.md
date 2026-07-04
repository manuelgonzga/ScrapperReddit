# Reddit Intent Worker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Python worker that streams Reddit in real time, filters posts/comments by user-defined keywords, scores purchase intent with Gemini 2.5 Flash, persists matches, and notifies users via Discord/Telegram.

**Architecture:** A single persistent Python process streams `r/all` via PRAW. A cheap in-memory keyword filter runs first; only matches are sent to Gemini for scoring + suggested-reply generation. Matches above threshold are written to Postgres and pushed to the user's configured notification channel(s). The stream loop reconnects with exponential backoff on failure. Business logic (keyword matching, scoring orchestration, notification formatting, backoff timing) is implemented as pure, dependency-injected functions so it is fully unit-testable without a live Reddit/Gemini/Postgres connection; only `main.py`'s wiring is exercised manually against staging.

**Tech Stack:** Python 3.11+, PRAW (Reddit API), google-generativeai (Gemini 2.5 Flash), SQLAlchemy 2.0 (Postgres in prod, SQLite in tests), requests (Discord/Telegram HTTP), pytest.

## Global Constraints

- Reddit access must go through the official API (PRAW) — no scraping/Playwright, per the approved design spec.
- AI classification uses Gemini 2.5 Flash exclusively (cost decision from spec).
- The keyword filter must run before any AI call — never call Gemini for text that doesn't match at least one active keyword.
- Notification channels for MVP: Discord (webhook) and Telegram (bot) only — no WhatsApp.
- A failed AI call or failed notification must never crash or stop the stream loop — log and continue.
- Database schema matches `docs/superpowers/specs/2026-07-04-reddit-intent-platform-design.md`: `users`, `keywords`, `notification_channels`, `hits`.

---

### Task 1: Project scaffolding and configuration loader

**Files:**
- Create: `worker/requirements.txt`
- Create: `worker/.env.example`
- Create: `worker/reddit_worker/__init__.py`
- Create: `worker/reddit_worker/config.py`
- Test: `worker/tests/test_config.py`
- Create: `worker/tests/__init__.py`

**Interfaces:**
- Produces: `load_config() -> Config` where `Config` is a dataclass with fields `reddit_client_id: str`, `reddit_client_secret: str`, `reddit_user_agent: str`, `database_url: str`, `gemini_api_key: str`, `telegram_bot_token: str`. Raises `RuntimeError` if any required env var is missing.

- [ ] **Step 1: Create the worker directory structure and dependency files**

Create `worker/requirements.txt`:

```
praw==7.7.1
google-generativeai==0.8.3
SQLAlchemy==2.0.35
psycopg2-binary==2.9.9
requests==2.32.3
python-dotenv==1.0.1
pytest==8.3.3
```

Create `worker/.env.example`:

```
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
REDDIT_USER_AGENT=reddit-intent-platform/0.1 by u/yourusername
DATABASE_URL=postgresql://user:password@host:5432/dbname
GEMINI_API_KEY=
TELEGRAM_BOT_TOKEN=
```

Create empty `worker/reddit_worker/__init__.py` and `worker/tests/__init__.py`.

- [ ] **Step 2: Write the failing test for config loading**

Create `worker/tests/test_config.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run (from `worker/`): `python -m pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.config'`

- [ ] **Step 3: Implement the config loader**

Create `worker/reddit_worker/config.py`:

```python
import os
from dataclasses import dataclass


@dataclass
class Config:
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str
    database_url: str
    gemini_api_key: str
    telegram_bot_token: str


def load_config() -> Config:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run (from `worker/`): `python -m pytest tests/test_config.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/requirements.txt worker/.env.example worker/reddit_worker/__init__.py worker/reddit_worker/config.py worker/tests/__init__.py worker/tests/test_config.py
git commit -m "feat(worker): add project scaffolding and config loader"
```

---

### Task 2: Database models and Postgres migration

**Files:**
- Create: `worker/reddit_worker/models.py`
- Create: `worker/migrations/001_init.sql`

**Interfaces:**
- Produces: SQLAlchemy declarative `Base`, and models `User`, `Keyword`, `NotificationChannel`, `Hit` (used by Task 3's repository functions and by test fixtures in Tasks 3+).
  - `User(id, email, created_at)`
  - `Keyword(id, user_id, text, threshold, active)`
  - `NotificationChannel(id, user_id, type, target, active)`
  - `Hit(id, keyword_id, post_url, subreddit, original_text, score, suggested_reply, notified, created_at)`

This task has no independent test — the models are exercised via Task 3's repository tests. It is scaffolding for Task 3's deliverable.

- [ ] **Step 1: Create the SQLAlchemy models**

Create `worker/reddit_worker/models.py`:

```python
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    keywords = relationship("Keyword", back_populates="user")
    notification_channels = relationship("NotificationChannel", back_populates="user")


class Keyword(Base):
    __tablename__ = "keywords"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(String, nullable=False)
    threshold = Column(Integer, default=60, nullable=False)
    active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="keywords")


class NotificationChannel(Base):
    __tablename__ = "notification_channels"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    type = Column(String, nullable=False)  # "discord" | "telegram"
    target = Column(String, nullable=False)  # webhook URL (discord) or chat_id (telegram)
    active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="notification_channels")


class Hit(Base):
    __tablename__ = "hits"

    id = Column(Integer, primary_key=True)
    keyword_id = Column(Integer, ForeignKey("keywords.id"), nullable=False)
    post_url = Column(String, nullable=False)
    subreddit = Column(String, nullable=False)
    original_text = Column(Text, nullable=False)
    score = Column(Integer, nullable=False)
    suggested_reply = Column(Text, nullable=True)
    notified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
```

- [ ] **Step 2: Create the Postgres migration matching the models**

Create `worker/migrations/001_init.sql`:

```sql
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE keywords (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    text TEXT NOT NULL,
    threshold INTEGER NOT NULL DEFAULT 60,
    active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE notification_channels (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    type TEXT NOT NULL CHECK (type IN ('discord', 'telegram')),
    target TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE hits (
    id SERIAL PRIMARY KEY,
    keyword_id INTEGER NOT NULL REFERENCES keywords(id),
    post_url TEXT NOT NULL,
    subreddit TEXT NOT NULL,
    original_text TEXT NOT NULL,
    score INTEGER NOT NULL,
    suggested_reply TEXT,
    notified BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_keywords_active ON keywords(active);
CREATE INDEX idx_notification_channels_user_active ON notification_channels(user_id, active);
CREATE INDEX idx_hits_keyword_id ON hits(keyword_id);
```

- [ ] **Step 3: Commit**

```bash
git add worker/reddit_worker/models.py worker/migrations/001_init.sql
git commit -m "feat(worker): add SQLAlchemy models and Postgres migration"
```

---

### Task 3: Repository functions (database access layer)

**Files:**
- Create: `worker/reddit_worker/repository.py`
- Test: `worker/tests/test_repository.py`

**Interfaces:**
- Consumes: `Base`, `User`, `Keyword`, `NotificationChannel`, `Hit` from `reddit_worker.models` (Task 2).
- Produces:
  - `get_active_keywords(session) -> list[dict]` — each dict has keys `id`, `user_id`, `text`, `threshold`. Used by Task 8's `KeywordCache`.
  - `get_active_notification_channels(session, user_id) -> list[dict]` — each dict has keys `type`, `target`. Used by Task 11's `main.py`.
  - `insert_hit(session, hit: dict) -> Hit` — `hit` dict has keys `keyword_id`, `post_url`, `subreddit`, `original_text`, `score`, `suggested_reply` (optional), `notified` (optional, default False). Used by Task 11's `main.py`.
  - `mark_notified(session, hit_id: int, notified: bool) -> None`. Used by Task 11's `main.py`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_repository.py`:

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from reddit_worker.models import Base, User, Keyword, NotificationChannel
from reddit_worker.repository import (
    get_active_keywords,
    get_active_notification_channels,
    insert_hit,
    mark_notified,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    s = SessionLocal()
    yield s
    s.close()


def test_get_active_keywords_excludes_inactive(session):
    user = User(email="a@example.com")
    session.add(user)
    session.commit()

    session.add(Keyword(user_id=user.id, text="alternativa a Jira", threshold=70, active=True))
    session.add(Keyword(user_id=user.id, text="inactive kw", threshold=60, active=False))
    session.commit()

    result = get_active_keywords(session)

    assert len(result) == 1
    assert result[0]["text"] == "alternativa a Jira"
    assert result[0]["threshold"] == 70
    assert result[0]["user_id"] == user.id


def test_get_active_notification_channels_filters_by_user_and_active(session):
    user1 = User(email="a@example.com")
    user2 = User(email="b@example.com")
    session.add_all([user1, user2])
    session.commit()

    session.add(NotificationChannel(user_id=user1.id, type="discord", target="https://discord.example/webhook", active=True))
    session.add(NotificationChannel(user_id=user1.id, type="telegram", target="123456", active=False))
    session.add(NotificationChannel(user_id=user2.id, type="discord", target="https://discord.example/other", active=True))
    session.commit()

    result = get_active_notification_channels(session, user1.id)

    assert result == [{"type": "discord", "target": "https://discord.example/webhook"}]


def test_insert_hit_and_mark_notified(session):
    user = User(email="a@example.com")
    session.add(user)
    session.commit()
    keyword = Keyword(user_id=user.id, text="React dev", threshold=60, active=True)
    session.add(keyword)
    session.commit()

    hit = insert_hit(session, {
        "keyword_id": keyword.id,
        "post_url": "https://reddit.com/r/forhire/abc",
        "subreddit": "forhire",
        "original_text": "necesito programador React",
        "score": 85,
        "suggested_reply": "Hola, somos...",
    })

    assert hit.id is not None
    assert hit.notified is False

    mark_notified(session, hit.id, True)
    session.refresh(hit)
    assert hit.notified is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_repository.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.repository'`

- [ ] **Step 3: Implement the repository functions**

Create `worker/reddit_worker/repository.py`:

```python
from sqlalchemy.orm import Session

from .models import Hit, Keyword, NotificationChannel


def get_active_keywords(session: Session) -> list[dict]:
    rows = session.query(Keyword).filter(Keyword.active.is_(True)).all()
    return [
        {"id": k.id, "user_id": k.user_id, "text": k.text, "threshold": k.threshold}
        for k in rows
    ]


def get_active_notification_channels(session: Session, user_id: int) -> list[dict]:
    rows = (
        session.query(NotificationChannel)
        .filter(
            NotificationChannel.user_id == user_id,
            NotificationChannel.active.is_(True),
        )
        .all()
    )
    return [{"type": c.type, "target": c.target} for c in rows]


def insert_hit(session: Session, hit: dict) -> Hit:
    row = Hit(
        keyword_id=hit["keyword_id"],
        post_url=hit["post_url"],
        subreddit=hit["subreddit"],
        original_text=hit["original_text"],
        score=hit["score"],
        suggested_reply=hit.get("suggested_reply"),
        notified=hit.get("notified", False),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def mark_notified(session: Session, hit_id: int, notified: bool) -> None:
    row = session.get(Hit, hit_id)
    row.notified = notified
    session.commit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_repository.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/repository.py worker/tests/test_repository.py
git commit -m "feat(worker): add database repository functions"
```

---

### Task 4: Keyword filter

**Files:**
- Create: `worker/reddit_worker/keyword_filter.py`
- Test: `worker/tests/test_keyword_filter.py`

**Interfaces:**
- Produces: `find_matches(text: str, keywords: list[dict]) -> list[dict]` where each keyword dict has at least a `text` key; returns the subset of `keywords` whose `text` appears (case-insensitively) in `text`. Used by Task 7's `handle_item`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_keyword_filter.py`:

```python
from reddit_worker.keyword_filter import find_matches


def test_finds_case_insensitive_match():
    keywords = [{"id": 1, "text": "alternativa a Jira", "threshold": 60, "user_id": 1}]
    text = "Estoy buscando una ALTERNATIVA A JIRA para mi equipo"
    assert find_matches(text, keywords) == keywords


def test_no_match_returns_empty_list():
    keywords = [{"id": 1, "text": "alternativa a Jira", "threshold": 60, "user_id": 1}]
    text = "Necesito ayuda con Python"
    assert find_matches(text, keywords) == []


def test_multiple_keywords_can_match_same_text():
    keywords = [
        {"id": 1, "text": "React", "threshold": 60, "user_id": 1},
        {"id": 2, "text": "programador", "threshold": 60, "user_id": 2},
    ]
    text = "necesito un programador React freelance"
    assert find_matches(text, keywords) == keywords


def test_empty_keyword_list_returns_empty():
    assert find_matches("cualquier texto", []) == []


def test_empty_text_returns_empty():
    keywords = [{"id": 1, "text": "React", "threshold": 60, "user_id": 1}]
    assert find_matches("", keywords) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_keyword_filter.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.keyword_filter'`

- [ ] **Step 3: Implement the filter**

Create `worker/reddit_worker/keyword_filter.py`:

```python
def find_matches(text: str, keywords: list[dict]) -> list[dict]:
    lower_text = text.lower()
    return [kw for kw in keywords if kw["text"].lower() in lower_text]
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_keyword_filter.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/keyword_filter.py worker/tests/test_keyword_filter.py
git commit -m "feat(worker): add case-insensitive keyword filter"
```

---

### Task 5: Gemini intent classification client

**Files:**
- Create: `worker/reddit_worker/ai_client.py`
- Test: `worker/tests/test_ai_client.py`

**Interfaces:**
- Produces:
  - `classify_intent(text: str, keyword: str, model) -> dict` returning `{"score": int, "reply": str | None}`. `model` is any object exposing `generate_content(prompt: str) -> object_with_.text`. Used by Task 11's `main.py`.
  - `IntentClassificationError(Exception)` raised when the model's response cannot be parsed. Used by Task 11's `main.py` to catch and degrade gracefully.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_ai_client.py`:

```python
import pytest

from reddit_worker.ai_client import classify_intent, IntentClassificationError


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModel:
    def __init__(self, response_text):
        self._response_text = response_text

    def generate_content(self, prompt):
        return FakeResponse(self._response_text)


def test_classify_intent_parses_valid_json():
    model = FakeModel('{"score": 85, "reply": "Hola, podemos ayudarte..."}')
    result = classify_intent("necesito programador React", "programador React", model)
    assert result == {"score": 85, "reply": "Hola, podemos ayudarte..."}


def test_classify_intent_strips_markdown_code_fences():
    model = FakeModel('```json\n{"score": 40, "reply": null}\n```')
    result = classify_intent("solo curioseando sobre React", "React", model)
    assert result == {"score": 40, "reply": None}


def test_classify_intent_raises_on_invalid_json():
    model = FakeModel("esto no es JSON")
    with pytest.raises(IntentClassificationError):
        classify_intent("texto", "keyword", model)
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_ai_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.ai_client'`

- [ ] **Step 3: Implement the client**

Create `worker/reddit_worker/ai_client.py`:

```python
import json

INTENT_PROMPT_TEMPLATE = """Eres un analista de intencion de compra B2B. Analiza el siguiente texto de Reddit que menciona la keyword "{keyword}".

Texto: "{text}"

Responde SOLO con un JSON con este formato exacto, sin texto adicional:
{{"score": <entero 0-100 representando que tan probable es que el autor busque activamente contratar/comprar una solucion relacionada con la keyword>, "reply": <string con una respuesta breve, util y no-spam sugerida para captar a este cliente, o null si score < 50>}}
"""


class IntentClassificationError(Exception):
    pass


def classify_intent(text: str, keyword: str, model) -> dict:
    prompt = INTENT_PROMPT_TEMPLATE.format(keyword=keyword, text=text)
    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:]
        parsed = json.loads(raw)
        return {"score": int(parsed["score"]), "reply": parsed.get("reply")}
    except Exception as exc:
        raise IntentClassificationError(str(exc)) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_ai_client.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/ai_client.py worker/tests/test_ai_client.py
git commit -m "feat(worker): add Gemini intent classification client"
```

---

### Task 6: Notifier (Discord + Telegram)

**Files:**
- Create: `worker/reddit_worker/notifier.py`
- Test: `worker/tests/test_notifier.py`

**Interfaces:**
- Produces:
  - `send_discord(webhook_url: str, hit: dict, http_post) -> bool`
  - `send_telegram(bot_token: str, chat_id: str, hit: dict, http_post) -> bool`
  - Both expect `hit` to have keys `subreddit`, `score`, `post_url`, `suggested_reply` (optional). `http_post` is any callable with signature `(url, json, timeout) -> object_with_.status_code`. Used by Task 11's `main.py`, which passes `requests.post`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_notifier.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_notifier.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.notifier'`

- [ ] **Step 3: Implement the notifier**

Create `worker/reddit_worker/notifier.py`:

```python
def send_discord(webhook_url: str, hit: dict, http_post) -> bool:
    content = (
        f"**Nuevo lead en r/{hit['subreddit']}**\n"
        f"Score de intencion: {hit['score']}\n"
        f"{hit['post_url']}\n\n"
        f"Respuesta sugerida:\n{hit.get('suggested_reply') or '(sin respuesta sugerida)'}"
    )
    response = http_post(webhook_url, json={"content": content}, timeout=10)
    return 200 <= response.status_code < 300


def send_telegram(bot_token: str, chat_id: str, hit: dict, http_post) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    text = (
        f"Nuevo lead en r/{hit['subreddit']}\n"
        f"Score de intencion: {hit['score']}\n"
        f"{hit['post_url']}\n\n"
        f"Respuesta sugerida:\n{hit.get('suggested_reply') or '(sin respuesta sugerida)'}"
    )
    response = http_post(url, json={"chat_id": chat_id, "text": text}, timeout=10)
    return 200 <= response.status_code < 300
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_notifier.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/notifier.py worker/tests/test_notifier.py
git commit -m "feat(worker): add Discord and Telegram notifiers"
```

---

### Task 7: Stream item orchestration (`handle_item`)

**Files:**
- Create: `worker/reddit_worker/stream_processing.py`
- Test: `worker/tests/test_stream_processing.py`

**Interfaces:**
- Consumes: `find_matches` from `reddit_worker.keyword_filter` (Task 4).
- Produces: `handle_item(text: str, url: str, subreddit: str, keywords: list[dict], classify_fn) -> list[dict]`. `classify_fn` has signature `(text: str, keyword: str) -> {"score": int, "reply": str | None}`. Returns a list of hit dicts with keys `keyword_id`, `user_id`, `post_url`, `subreddit`, `original_text`, `score`, `suggested_reply` — this exact shape is consumed by `repository.insert_hit` (Task 3) in Task 11's `main.py`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_stream_processing.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_stream_processing.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.stream_processing'`

- [ ] **Step 3: Implement the orchestration function**

Create `worker/reddit_worker/stream_processing.py`:

```python
from .keyword_filter import find_matches


def handle_item(text: str, url: str, subreddit: str, keywords: list[dict], classify_fn) -> list[dict]:
    hits = []
    for kw in find_matches(text, keywords):
        result = classify_fn(text, kw["text"])
        if result["score"] >= kw["threshold"]:
            hits.append({
                "keyword_id": kw["id"],
                "user_id": kw["user_id"],
                "post_url": url,
                "subreddit": subreddit,
                "original_text": text,
                "score": result["score"],
                "suggested_reply": result.get("reply"),
            })
    return hits
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_stream_processing.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/stream_processing.py worker/tests/test_stream_processing.py
git commit -m "feat(worker): add handle_item orchestration combining filter and AI scoring"
```

---

### Task 8: Keyword cache with periodic refresh

**Files:**
- Create: `worker/reddit_worker/keyword_cache.py`
- Test: `worker/tests/test_keyword_cache.py`

**Interfaces:**
- Produces: `KeywordCache(fetch_fn, refresh_interval_seconds: int = 60, time_fn=time.monotonic)` with method `get() -> list[dict]`. `fetch_fn` is a zero-arg callable returning `list[dict]` (in Task 11's `main.py`, wraps `repository.get_active_keywords`). Used by Task 11's `main.py`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_keyword_cache.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_keyword_cache.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.keyword_cache'`

- [ ] **Step 3: Implement the cache**

Create `worker/reddit_worker/keyword_cache.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_keyword_cache.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/keyword_cache.py worker/tests/test_keyword_cache.py
git commit -m "feat(worker): add periodically-refreshed keyword cache"
```

---

### Task 9: Reddit item adapter (extract text/url/subreddit from PRAW objects)

**Files:**
- Create: `worker/reddit_worker/reddit_adapter.py`
- Test: `worker/tests/test_reddit_adapter.py`

**Interfaces:**
- Produces:
  - `extract_item_text(item) -> str` — `item` is a PRAW `Submission` (has `.title`, `.selftext`) or `Comment` (has `.body`, no `.title`).
  - `extract_item_url(item) -> str` — uses `item.permalink`.
  - `extract_subreddit(item) -> str` — uses `item.subreddit`.
  - All used by Task 11's `main.py`.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_reddit_adapter.py`:

```python
from types import SimpleNamespace

from reddit_worker.reddit_adapter import extract_item_text, extract_item_url, extract_subreddit


def test_extract_item_text_from_submission():
    item = SimpleNamespace(title="Busco alternativa a Jira", selftext="Somos un equipo de 5 personas")
    assert extract_item_text(item) == "Busco alternativa a Jira\nSomos un equipo de 5 personas"


def test_extract_item_text_from_submission_without_selftext():
    item = SimpleNamespace(title="Busco alternativa a Jira", selftext="")
    assert extract_item_text(item) == "Busco alternativa a Jira"


def test_extract_item_text_from_comment():
    item = SimpleNamespace(body="Yo uso Linear, es mucho mejor")
    assert extract_item_text(item) == "Yo uso Linear, es mucho mejor"


def test_extract_item_url():
    item = SimpleNamespace(permalink="/r/programming/comments/abc123/title/")
    assert extract_item_url(item) == "https://www.reddit.com/r/programming/comments/abc123/title/"


def test_extract_subreddit():
    item = SimpleNamespace(subreddit="programming")
    assert extract_subreddit(item) == "programming"
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_reddit_adapter.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.reddit_adapter'`

- [ ] **Step 3: Implement the adapter**

Create `worker/reddit_worker/reddit_adapter.py`:

```python
def extract_item_text(item) -> str:
    if hasattr(item, "title"):
        body = item.selftext or ""
        return f"{item.title}\n{body}".strip()
    return item.body or ""


def extract_item_url(item) -> str:
    return f"https://www.reddit.com{item.permalink}"


def extract_subreddit(item) -> str:
    return str(item.subreddit)
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_reddit_adapter.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/reddit_adapter.py worker/tests/test_reddit_adapter.py
git commit -m "feat(worker): add adapter to extract text/url/subreddit from PRAW items"
```

---

### Task 10: Reconnect backoff calculation

**Files:**
- Create: `worker/reddit_worker/reconnect.py`
- Test: `worker/tests/test_reconnect.py`

**Interfaces:**
- Produces: `next_backoff_seconds(current: float, max_backoff: float = 60.0) -> float`. Used by Task 11's `main.py` stream loop to compute sleep time after a connection failure.

- [ ] **Step 1: Write the failing tests**

Create `worker/tests/test_reconnect.py`:

```python
from reddit_worker.reconnect import next_backoff_seconds


def test_first_backoff_is_one_second():
    assert next_backoff_seconds(0) == 1.0


def test_backoff_doubles():
    assert next_backoff_seconds(1.0) == 2.0
    assert next_backoff_seconds(2.0) == 4.0


def test_backoff_caps_at_max():
    assert next_backoff_seconds(50.0, max_backoff=60.0) == 60.0
    assert next_backoff_seconds(60.0, max_backoff=60.0) == 60.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run (from `worker/`): `python -m pytest tests/test_reconnect.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reddit_worker.reconnect'`

- [ ] **Step 3: Implement the backoff function**

Create `worker/reddit_worker/reconnect.py`:

```python
def next_backoff_seconds(current: float, max_backoff: float = 60.0) -> float:
    return min(current * 2, max_backoff) if current > 0 else 1.0
```

- [ ] **Step 4: Run tests to verify they pass**

Run (from `worker/`): `python -m pytest tests/test_reconnect.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add worker/reddit_worker/reconnect.py worker/tests/test_reconnect.py
git commit -m "feat(worker): add exponential backoff calculation for stream reconnects"
```

---

### Task 11: Wire the main entrypoint and document manual staging validation

**Files:**
- Create: `worker/reddit_worker/main.py`
- Create: `worker/README.md`

**Interfaces:**
- Consumes: `load_config` (Task 1), `KeywordCache` (Task 8), `next_backoff_seconds` (Task 10), `extract_item_text`/`extract_item_url`/`extract_subreddit` (Task 9), `get_active_keywords`/`get_active_notification_channels`/`insert_hit`/`mark_notified` (Task 3), `handle_item` (Task 7), `send_discord`/`send_telegram` (Task 6), `classify_intent`/`IntentClassificationError` (Task 5).
- Produces: `run() -> None`, the process entrypoint (invoked via `if __name__ == "__main__"`).

This task has no automated test — it wires a live PRAW stream, a live Postgres connection, and a live Gemini client, none of which are available in CI. Per the design spec's testing section, this is validated manually in staging.

- [ ] **Step 1: Implement `main.py`**

Create `worker/reddit_worker/main.py`:

```python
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
            all_sent = True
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
```

- [ ] **Step 2: Write the manual staging validation guide**

Create `worker/README.md`:

```markdown
# Reddit Intent Worker

## Setup

1. `cd worker`
2. `python -m venv .venv && source .venv/bin/activate` (or `.venv\Scripts\activate` on Windows)
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and fill in:
   - `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` / `REDDIT_USER_AGENT`: create a "script" app at https://www.reddit.com/prefs/apps
   - `DATABASE_URL`: your Supabase Postgres connection string
   - `GEMINI_API_KEY`: from Google AI Studio
   - `TELEGRAM_BOT_TOKEN`: create a bot via @BotFather on Telegram
5. Apply `migrations/001_init.sql` to your Postgres database.

## Running tests

```bash
python -m pytest -v
```

## Manual staging validation (before each release)

The PRAW stream loop in `main.py` cannot be exercised in CI — validate manually:

1. Insert a test user, an active keyword (e.g. `text="programador React"`, low `threshold` like `10` so it's easy to trigger), and a Discord notification channel row (webhook URL of a private test server) directly into the staging database.
2. Run `python -m reddit_worker.main` from the `worker/` directory.
3. Post a test submission on a low-traffic subreddit you control that contains the keyword text, or wait for an organic match on `r/all`.
4. Confirm within a few seconds:
   - A message arrives in the test Discord channel with subreddit, score, link, and suggested reply.
   - A row appears in the `hits` table with `notified = true`.
5. Kill the network connection briefly (e.g. disable Wi-Fi for 10s) and confirm the worker logs a reconnect attempt and resumes processing afterward without crashing.
```

- [ ] **Step 3: Run the full test suite to confirm nothing broke**

Run (from `worker/`): `python -m pytest -v`
Expected: PASS (all tests from Tasks 1, 3, 4, 5, 6, 7, 8, 9, 10 — 29 tests total)

- [ ] **Step 4: Commit**

```bash
git add worker/reddit_worker/main.py worker/README.md
git commit -m "feat(worker): wire main entrypoint and document staging validation"
```

---

## Plan Self-Review Notes

- **Spec coverage:** Reddit official API (Task 11 via praw) ✓, keyword filter before AI call (Task 7 enforces this — `classify_fn` only called on matches) ✓, Gemini 2.5 Flash (Task 5, 11) ✓, Discord + Telegram notifications (Task 6, 11) ✓, resilience/reconnect with backoff (Task 10, 11) ✓, AI failure doesn't stop stream (Task 11's `classify_fn` wrapper catches `IntentClassificationError`) ✓, notification failure still persists hit with `notified=false` (Task 3's `insert_hit` defaults `notified=False`, Task 11 marks it based on actual send result) ✓, keyword cache refresh every ~60s (Task 8) ✓, data model matches spec (Task 2) ✓.
- **Placeholder scan:** none found — every step has complete code.
- **Type consistency:** hit dict shape (`keyword_id`, `user_id`, `post_url`, `subreddit`, `original_text`, `score`, `suggested_reply`) is identical across Task 7's `handle_item` output, Task 3's `insert_hit` input, and Task 11's usage. `KeywordCache.get()` return type (`list[dict]` with `id`/`user_id`/`text`/`threshold`) matches `get_active_keywords`'s return type and `find_matches`'/`handle_item`'s expected keyword dict shape.
