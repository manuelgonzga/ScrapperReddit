def find_matches(text: str, keywords: list[dict]) -> list[dict]:
    lower_text = text.lower()
    return [kw for kw in keywords if kw["text"].lower() in lower_text]
