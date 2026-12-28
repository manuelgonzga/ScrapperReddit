# Reddit Intent Worker

Python worker that streams Reddit, finds posts matching a set of keywords, scores their purchase intent with an LLM and sends notifications.

## Features

- Real-time stream of submissions and comments
- Keyword filter with cache
- AI intent scoring and suggested reply
- Discord and Telegram notifications
- Automatic reconnection and unit tests

Built with Python, PRAW, Google Gemini, SQLAlchemy, PostgreSQL, pytest.

## Getting started

See [worker/README.md](worker/README.md).
