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
