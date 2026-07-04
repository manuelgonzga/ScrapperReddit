def send_discord(webhook_url: str, hit: dict, http_post) -> bool:
    content = (
        f"**Nuevo lead en r/{hit['subreddit']}**\n"
        f"Score de intencion: {hit['score']}\n"
        f"{hit['post_url']}\n\n"
        f"Respuesta sugerida:\n{hit.get('suggested_reply') or '(sin respuesta sugerida)'}"
    )
    try:
        response = http_post(webhook_url, json={"content": content}, timeout=10)
    except Exception:
        return False
    return 200 <= response.status_code < 300


def send_telegram(bot_token: str, chat_id: str, hit: dict, http_post) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    text = (
        f"Nuevo lead en r/{hit['subreddit']}\n"
        f"Score de intencion: {hit['score']}\n"
        f"{hit['post_url']}\n\n"
        f"Respuesta sugerida:\n{hit.get('suggested_reply') or '(sin respuesta sugerida)'}"
    )
    try:
        response = http_post(url, json={"chat_id": chat_id, "text": text}, timeout=10)
    except Exception:
        return False
    return 200 <= response.status_code < 300
