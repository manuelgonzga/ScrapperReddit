import json

INTENT_PROMPT_TEMPLATE = """Eres un analista de intencion de compra B2B. Analiza el siguiente texto de Reddit que menciona la keyword "{keyword}".

Texto: "{text}"

Responde SOLO con un JSON con este formato exacto, sin texto adicional:
{{"score": <entero 0-100 representando que tan probable es que el autor busque activamente contratar/comprar una solucion relacionada con la keyword>, "reply": <string con una respuesta breve, util y no-spam sugerida para captar a este cliente, o null si score < 50>}}
"""


class IntentClassificationError(Exception):
    pass


def classify_intent(text: str, keyword: str, model) -> dict:
    prompt = INTENT_PROMPT_TEMPLATE.format(keyword=keyword, text=text)
    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:]
        parsed = json.loads(raw)
        return {"score": int(parsed["score"]), "reply": parsed.get("reply")}
    except Exception as exc:
        raise IntentClassificationError(str(exc)) from exc
