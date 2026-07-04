def extract_item_text(item) -> str:
    if hasattr(item, "title"):
        body = item.selftext or ""
        return f"{item.title}\n{body}".strip()
    return item.body or ""


def extract_item_url(item) -> str:
    return f"https://www.reddit.com{item.permalink}"


def extract_subreddit(item) -> str:
    return str(item.subreddit)
