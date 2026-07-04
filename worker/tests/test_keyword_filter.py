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
