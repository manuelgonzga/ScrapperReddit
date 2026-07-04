from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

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
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
