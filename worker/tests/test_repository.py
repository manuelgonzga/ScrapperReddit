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
