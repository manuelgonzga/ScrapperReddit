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
