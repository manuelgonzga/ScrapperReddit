import pytest

from reddit_worker.ai_client import classify_intent, IntentClassificationError


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModel:
    def __init__(self, response_text):
        self._response_text = response_text

    def generate_content(self, prompt):
        return FakeResponse(self._response_text)


def test_classify_intent_parses_valid_json():
    model = FakeModel('{"score": 85, "reply": "Hola, podemos ayudarte..."}')
    result = classify_intent("necesito programador React", "programador React", model)
    assert result == {"score": 85, "reply": "Hola, podemos ayudarte..."}


def test_classify_intent_strips_markdown_code_fences():
    model = FakeModel('```json\n{"score": 40, "reply": null}\n```')
    result = classify_intent("solo curioseando sobre React", "React", model)
    assert result == {"score": 40, "reply": None}


def test_classify_intent_raises_on_invalid_json():
    model = FakeModel("esto no es JSON")
    with pytest.raises(IntentClassificationError):
        classify_intent("texto", "keyword", model)
