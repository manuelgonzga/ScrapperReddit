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
