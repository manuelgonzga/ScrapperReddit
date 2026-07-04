# Plataforma de Inteligencia y Captación en Reddit — Diseño MVP

**Fecha:** 2026-07-04
**Alcance:** MVP core (sin billing) — scraper/worker, clasificación de intención con IA, notificaciones, dashboard de configuración multi-tenant.

## Objetivo

Permitir a agencias de marketing y freelancers introducir keywords de interés (ej. "busco alternativa a Jira", "necesito programador React") y recibir notificaciones casi en tiempo real cuando Reddit produce un post o comentario que coincide, junto con un score de intención de compra y una respuesta sugerida generada por IA.

## Fuera de alcance (MVP)

- Billing/suscripciones (Stripe). Se añade en una fase posterior.
- WhatsApp como canal de notificación (se añade después de validar Discord/Telegram).
- Analítica avanzada, roles de equipo, exportación de datos.

## Arquitectura

Tres componentes desplegados de forma independiente:

1. **Worker de streaming (Python, proceso persistente 24/7 en Railway/Render)**
2. **Dashboard web (Next.js en Vercel)**
3. **Base de datos (PostgreSQL en Supabase)**

### Por qué streaming persistente y no polling/serverless

El worker usa `praw`'s streaming API sobre `r/all` (submissions + comments) en vez de:
- **Polling periódico vía cron**: más lento (latencia de minutos) y no aporta ventaja de coste real, ya que el streaming de PRAW internamente también es polling eficiente contra `/new` con deduplicación — el límite de 100 queries/min de la API de Reddit (gratis) aplica igual en ambos casos.
- **Serverless (funciones programadas)**: PRAW's streaming requiere una conexión persistente que no encaja en un modelo request/response serverless; forzarlo a polling perdería la ventaja de "tiempo real" que es la propuesta de valor central.

El coste incremental de un worker persistente (~$5-7/mes en un plan hobby) es marginal frente al ingreso objetivo ($20/mes por cliente) y no compite con el coste que sí escala con volumen (llamadas a IA).

## Flujo de datos end-to-end

1. Reddit publica un post/comentario nuevo → el worker lo recibe vía stream de `r/all`.
2. El worker normaliza el texto (título + body para submissions, body para comments).
3. **Filtro de keywords en memoria**: se compara el texto contra el set de keywords activas de todos los usuarios (cacheado en memoria, refrescado desde Postgres cada ~60s). Matching simple case-insensitive. Este filtro es intencionalmente barato — evita llamar a la IA en el 99%+ de los posts que no son relevantes para nadie.
4. **Solo si hay match de keyword** → se llama a **Gemini 2.5 Flash** con el texto del post + la keyword, para:
   - Puntuar intención de compra (0-100).
   - Si el score supera el umbral configurado (default 60, configurable por usuario), generar una respuesta breve, útil y no-spammy sugerida.
5. Si `score >= umbral`: se inserta un registro en la tabla `hits` y se dispara notificación en paralelo al/los canal(es) configurado(s) por el usuario dueño de esa keyword (Discord y/o Telegram).
6. El dashboard lee de `hits` para mostrar historial; no necesita ser tiempo real en sí mismo (polling normal de página).

## Modelo de datos (PostgreSQL)

- **users**: id, email, fecha_registro.
- **keywords**: id, user_id (FK), texto, umbral_intencion (default 60), activo (bool).
- **notification_channels**: id, user_id (FK), tipo (`discord` | `telegram`), destino (webhook URL o chat_id), activo (bool).
- **hits**: id, keyword_id (FK), post_url, subreddit, texto_original, score, respuesta_sugerida, timestamp, notificado (bool).

## Componentes en detalle

### Worker de streaming
- Loop principal con reconexión: envuelve el stream de PRAW en try/except con backoff exponencial si la conexión cae.
- Cache en memoria de keywords activas, refrescada cada ~60s desde Postgres (evita golpear la DB en el hot path).
- Cliente de Gemini con reintento único (1 retry con backoff corto) ante fallo/timeout; si falla igualmente, se descarta ese post individual sin bloquear el stream, y se loggea el error.

### Notificador
- Módulo que recibe un "hit" y lo envía a los canales activos del usuario:
  - **Discord**: webhook HTTP POST.
  - **Telegram**: Bot API `sendMessage`.
- Formato del mensaje: subreddit, extracto del post, score de intención, link directo, respuesta sugerida lista para copiar/pegar.
- Si la notificación falla (webhook caído, bot bloqueado): se reintenta 1 vez; el hit se guarda igualmente en la DB marcado `notificado=false` para que el usuario lo vea en el dashboard aunque el push haya fallado.

### Dashboard web
- Auth de usuarios (registro/login).
- CRUD de keywords (texto + umbral de sensibilidad opcional).
- Configuración de canales de notificación (webhook Discord, bot/chat Telegram).
- Vista de historial de hits: hilo detectado, subreddit, score, respuesta sugerida, link al post original, estado de notificación.

## Testing

- Unitarios: filtro de keywords (matching, case-insensitivity, edge cases de keywords vacías/muy cortas).
- Unitarios: cliente de Gemini con respuestas mockeadas (sin gastar tokens reales en CI).
- Integración: notificador contra un webhook de Discord de prueba.
- El stream de PRAW en sí no se testea en CI (requiere cuenta real de Reddit) — se valida manualmente en staging antes de cada release.

## Decisiones clave y alternativas descartadas

| Decisión | Elegido | Alternativa descartada | Razón |
|---|---|---|---|
| Fuente de datos | API oficial de Reddit (PRAW) | Scraping con Playwright | Cumple ToS, más estable, suficiente para el volumen objetivo |
| Backend | Python | Node.js/TypeScript | PRAW es más maduro que snoowrap; ecosistema de IA fuerte |
| Modelo de IA | Gemini 2.5 Flash | GPT-4o-mini, Claude Haiku 4.5 | Más barato (~$0.075/1M input) y con free tier generoso |
| Notificaciones MVP | Discord + Telegram | + WhatsApp | WhatsApp requiere Twilio/Meta Business API, más fricción/coste; se añade después |
| Estrategia de captura | Streaming persistente sobre r/all | Polling periódico, serverless | Latencia real "al instante"; coste de hosting marginal |
| Multi-tenancy | Desde el MVP | Single-tenant primero | Evita rediseñar el modelo de datos cuando se empiece a vender |
| Base de datos | PostgreSQL (Supabase) | SQLite | Soporta bien relaciones multi-tenant; Supabase da DB+auth+hosting rápido |
