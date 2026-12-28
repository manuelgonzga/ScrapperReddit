# Reddit Intent Worker

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)


Python worker that streams Reddit, finds posts matching a set of keywords, scores their purchase intent with an LLM and sends notifications.

## Features

- Real-time stream of submissions and comments
- Keyword filter with cache
- AI intent scoring and suggested reply
- Discord and Telegram notifications
- Automatic reconnection and unit tests

## Tech stack

Python · PRAW · Google Gemini · SQLAlchemy · PostgreSQL · pytest

## Getting started

See [worker/README.md](worker/README.md). Design notes are in `docs/`.
