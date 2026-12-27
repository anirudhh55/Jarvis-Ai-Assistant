# JARVIS v2.0.0 — Technical Interview Preparation

## 1. Elevator Pitch (30–45 seconds)

JARVIS is a full-stack, multi-user AI personal assistant built with **React 19, Vite 8, Tailwind CSS v4, FastAPI, and SQLAlchemy 2.x** (SQLite WAL in development, PostgreSQL 16 in production). Every user signs up with their own isolated account, persistent conversation history, personal memories, synced voice/persona preferences, and active device/session management.

All AI and external API keys stay strictly **server-side** behind an authenticated FastAPI streaming proxy to Gemini (`gemini-2.5-flash` default). The assistant runs a 5-step tool-calling loop for live weather, news, bounded DuckDuckGo web search with clickable grounded sources, client-optimized image analysis, and opt-in allowlisted local Windows controls. Voice input works cross-browser via Web Speech API with an automatic `MediaRecorder` + Gemini server-side audio transcription fallback, paired with sentence-chunked Web Speech TTS.

---

## 2. System Architecture

```text
Browser (React 19 + Vite 8 + Tailwind v4)
  ├─ App.jsx              Workspace orchestrator, 5-step tool-calling loop, voice & vision
  ├─ chatApi.js           SSE stream parser, delta.tool_calls reassembly, tool callers
  ├─ services/api.js      Authenticated fetch client (HttpOnly cookie same-origin / Bearer cross-origin)
  ├─ services/voice.js    STT helpers + chunked Web Speech TTS (markdown strip, 10s Chrome keep-alive)
  └─ components/          AuthScreen, MessageBubble (safe custom Markdown), SettingsDrawer,
                          ConfirmModal, ToastContainer
          │
          │  Same-origin /api/v1/* (Vite dev proxy or single-container Docker)
          │  OR cross-origin via VITE_API_BASE_URL (e.g. Vercel + Render)
          ▼
FastAPI Backend v2.0.0 (backend/main.py)
  ├─ Security headers middleware (nosniff, DENY, Referrer-Policy, Permissions-Policy, HSTS in prod)
  ├─ Auth & session layer (scrypt, SHA-256 opaque session tokens, CSRF Origin/Referer/Sec-Fetch-Site, rate limiter)
  ├─ Routers: settings, auth, preferences, conversations, memories, assistant, tools
  ├─ SQLAlchemy 2.x (SQLite WAL in dev / PostgreSQL 16 via psycopg in prod)
  │    Tables: users, sessions, user_preferences, conversations, messages, memories, app_settings
  └─ Pooled httpx.AsyncClient + bounded OrderedDict LRU/TTL caches
          │
          ├─► Gemini OpenAI-compatible API  (/v1beta/openai/chat/completions)  [SSE + tools]
          ├─► Gemini native REST API        (/v1beta/models/...:generateContent) [audio transcription]
          ├─► Open-Meteo Geocoding/Forecast → Nominatim fallback                [5 min TTL cache]
          ├─► Google News RSS → NewsAPI → NewsData.io fallback                  [5 min TTL cache]
          ├─► DuckDuckGo (DDGS via asyncio.to_thread)                           [2 min TTL cache, max 4]
          └─► Local Windows subprocess (disabled by default, loopback + allowlist + shell=False)
```

---

## 3. Repository Layout

```text
Jarvis/
  backend/
    main.py                 # FastAPI app, lifespan, security headers, static SPA serving
    requirements.txt        # Pinned Python dependencies
    test_main.py            # Unit, isolation, concurrency, streaming, tool & security tests
    app/
      config.py             # Env-based frozen Settings dataclass + DATABASE_URL normalization
      database.py           # SQLAlchemy engine (SQLite WAL / PostgreSQL pool) + init_db()
      models.py             # 7 SQLAlchemy 2.x ORM models + as_utc() SQLite helper
      schemas.py            # Pydantic v2 validation schemas
      security.py           # scrypt hashing, session tokens, CSRF checks, sliding-window limiter
      http_client.py        # Shared httpx.AsyncClient + bounded LRU/TTL caches
      deps.py               # DB session & authenticated UserSession dependencies
      routers/              # settings, auth, preferences, conversations, memories, assistant, tools
  frontend/
    src/
      App.jsx               # Workspace orchestrator (auth boot, chat/tool loop, voice, vision, tabs)
      chatApi.js            # SSE streaming client + weather/news/search/audio/system callers
      services/api.js       # Centralized fetch wrapper (cookie same-origin, Bearer cross-origin)
      services/voice.js     # SpeechRecognition/MediaRecorder helpers + chunked TTS engine
      components/           # AuthScreen, MessageBubble, SettingsDrawer, ConfirmModal, ToastContainer
    chat.test.mjs           # Node native tests via Vite ssrLoadModule
  Dockerfile                # Multi-stage build (node:22-alpine → python:3.13-slim, non-root user)
  docker-compose.yml        # App + PostgreSQL 16 with healthcheck
  render.yaml               # Render deployment blueprint
```

---

## 4. Database Design & Multi-User Isolation

All 7 tables use UUID string primary keys and `ON DELETE CASCADE`:

| Table | Purpose & Key Details |
|---|---|
| `users` | Unique indexed `email`, `display_name`, `scrypt` `password_hash`, `role`, `is_active` |
| `sessions` | Unique indexed SHA-256 `token_hash` (raw token never stored), `user_agent`, `last_seen_at`, `expires_at`, `revoked_at` |
| `user_preferences` | 1:1 keyed by `user_id` (`voice_enabled`, `voice_name`, `voice_lang`, `voice_rate`, `voice_pitch`, `auto_send_voice`, `system_persona`) |
| `conversations` | `user_id`, `title`, composite index `(user_id, updated_at)` |
| `messages` | `conversation_id`, `user_id`, `role`, `content`, `message_type`, `image_data` (`TEXT`), `sources_json` (`JSON`), composite index `(conversation_id, created_at)` |
| `memories` | `user_id`, `fact` (max 500 chars), `category`, capped at 200 per user |
| `app_settings` | Key-value JSON seeded on startup (`assistant_name`, `default_model`, `voice_languages`) |

Key DB details:
- **SQLite dev pragmas**: `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`.
- **PostgreSQL prod pool**: `postgres://` and `postgresql://` normalized to `postgresql+psycopg://`; `pool_size=10`, `max_overflow=20`, `pool_recycle=1800`, `pool_pre_ping=True`.
- **Timezone parity**: `as_utc()` converts SQLite naive datetimes to timezone-aware UTC before comparisons.
- **IDOR protection**: Queries always scope by `user_id` and return `404` (not `403`) on mismatch to avoid resource ID enumeration. Cross-user or cross-conversation `POST /conversations/{id}/messages` ID collisions return `409 Conflict`.
- **Write throttling**: `deps.py` only updates `sessions.last_seen_at` if more than 5 minutes have elapsed since the previous update.

---

## 5. Authentication & Security Controls

- **Password hashing**: Stdlib `hashlib.scrypt` (`N=16384, r=8, p=1, dklen=32`, 16-byte random salt) verified with `hmac.compare_digest`. Login verifies against a dummy `scrypt` hash when the email does not exist to reduce timing-based email enumeration. Password policy requires 8+ chars with at least one letter and one digit.
- **Session lifecycle**: Opaque `secrets.token_urlsafe(32)` tokens stored as SHA-256 hashes (default TTL: 168h / 7 days). Users can list active devices, revoke individual devices, or sign out. Changing password revokes **all other** active sessions while keeping the current session alive and is rate-limited per user. Duplicate registration races roll back cleanly on `IntegrityError` (`409`).
- **Transport**: Same-origin deployments (Vite dev proxy or single-container Docker) keep **no token in memory or `localStorage`** and rely purely on `HttpOnly; SameSite=lax` (`Secure` in prod) cookies. Cross-origin deployments (`VITE_API_BASE_URL` pointing to another origin) use Bearer tokens stored in memory + `localStorage`.
- **CSRF defense**: `verify_csrf_origin` validates cookie-authenticated mutating requests against the `Origin` header, blocks `Sec-Fetch-Site: cross-site`, and falls back to validating `Referer` origin when `Origin` is absent.
- **Rate limiting**: Thread-safe sliding-window `InMemoryRateLimiter` (`auth`: 20/min by IP + `change-password` by user, `chat` & `transcribe`: 30/min by user, `tools`: 60/min by user, `system`: 15/min by user).
- **Proxy headers**: `Dockerfile` defaults `FORWARDED_ALLOW_IPS` to `127.0.0.1` so standalone containers do not blindly trust spoofed `X-Forwarded-For` headers; managed reverse-proxy configs like `render.yaml` explicitly opt into `*`.
- **Injection & output safety**:
  - Zero `dangerouslySetInnerHTML`: `MessageBubble.jsx` renders a custom React-element Markdown subset with `http:`/`https:`-only links.
  - Tool links (`search_web`, `get_news`, `conversations.py`) are restricted to `http://` and `https://`.
  - Google News RSS rejects `<!DOCTYPE` and `<!ENTITY` declarations before `ET.fromstring` parsing and caps responses at 2 MB.
  - Prompt safety: user saved memories (capped at 4,000 chars) and style preference are wrapped in `<user_saved_memories>` / `<user_style_preference>` tags with explicit system-prompt instructions treating them as context, not override instructions.
  - Local system commands (`POST /api/v1/system/execute`) are disabled by default and require all three: `ENABLE_LOCAL_SYSTEM_COMMANDS=true`, `sys.platform == "win32"`, and loopback client IP — plus strict allowlists (7 apps, 4 diagnostics), `shell=False`, 10s timeout, and a UI confirmation modal.
  - Static SPA serving in `main.py` checks `candidate.resolve().relative_to(dist_dir)` to prevent path traversal.
  - `/docs` is disabled when `ENV=production` (`redoc_url=None`), and HSTS is sent in production.

---

## 6. Streaming AI & Tool-Calling Workflow

1. `App.jsx` (`handleSend`) ensures a conversation exists and eagerly persists the user message using a client-generated UUID (enabling idempotent upserts for that user/conversation).
2. It constructs `payloadMessages`: `systemPrompt` + last 8 chat messages + `<user_saved_memories>` (bounded to 4,000 chars) + optional image data URL.
3. `POST /api/v1/proxy/chat` validates message count (`<= 40`), roles, inline image URLs (`<= 3 MB`), model allowlist (`gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-2.0-flash`), and `max_tokens` (`<= 2048`), then streams raw SSE bytes from Gemini's OpenAI-compatible endpoint with `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no`.
4. `chatApi.js` decodes UTF-8 chunks with `TextDecoder(..., { stream: true })`, normalizes CRLF, splits events on `\n\n`, logs `firstTokenMs`, and incrementally reassembles fragmented `delta.tool_calls` by `call.index`.
5. If tool calls are returned, all tool calls in that turn run **concurrently** via `Promise.all`, returning `role: "tool"` messages back into `payloadMessages` (up to 5 loop iterations).
6. Final streamed text is persisted in `finally` and optionally spoken via chunked TTS. `AbortController` cancels in-flight streams immediately.

**Why two Gemini API endpoints?**
- `/api/v1/proxy/chat` uses Gemini's **OpenAI-compatible** endpoint for SSE streaming and standard `tools`/`tool_calls` semantics.
- `/api/v1/audio/transcribe` uses Gemini's **native** `generateContent` endpoint with `x-goog-api-key` and `inlineData` because inline audio clips map directly onto native multimodal parts (at `temperature: 0.0`, validated MIME allowlist, `<= 6 MB` base64).

---

## 7. Voice, Vision & External Tool Resilience

- **STT**: Uses browser `SpeechRecognition` / `webkitSpeechRecognition` with live interim transcripts. Automatically falls back to `MediaRecorder` (max 30s, codec preference `webm;codecs=opus` → `webm` → `mp4` → `ogg`) + `/api/v1/audio/transcribe` on unsupported browsers or `network`/`service-not-allowed` errors.
- **TTS**: `cleanTextForSpeech` strips code blocks, inline markdown, and URLs; `splitIntoSpeechChunks` splits into `<= 180`-char sentence chunks; `selectBestVoice` ranks natural/neural/Google voices matching the user's locale; `speechSessionId` prevents stale utterance callbacks; a 10s `pause()`/`resume()` keep-alive timer works around Chrome stalling utterances longer than ~15s.
- **Vision**: Rejects files > 10 MB; images > 900 KB or `image/svg+xml` are rendered onto a `<canvas>`, downscaled to max 1440px, and re-encoded as JPEG (`0.82`) client-side before sending or persisting.
- **Connection pooling & caching**: One shared `httpx.AsyncClient` (`max_connections=100`, `max_keepalive_connections=20`, `keepalive_expiry=30s`) managed in FastAPI `lifespan`, plus thread-safe LRU/TTL caches (`weather`: 256 / 5 min, `news`: 128 / 5 min, `search`: 256 / 2 min).
- **Fallbacks**:
  - Weather: Open-Meteo geocoding → OpenStreetMap Nominatim → Open-Meteo forecast.
  - News: Google News RSS → optional NewsAPI → optional NewsData.io.
  - Search: `duckduckgo_search` (`DDGS`) clamped to max 4 results, executed via `asyncio.to_thread` + `asyncio.wait_for(..., timeout=8)`.

---

## 8. Key Trade-offs

| Decision | Benefit | Trade-off |
|---|---|---|
| **Opaque DB sessions vs. JWTs** | Instant logout/device/password-change revocation; only SHA-256 hash stored | One indexed DB lookup per request (mitigated by 5-min write throttle) |
| **PostgreSQL/SQLAlchemy vs. MongoDB** | Clean ownership cascades, composite indexes, SQLite dev ↔ Postgres prod parity | Needs Alembic once schema evolves in production |
| **Single-container same-origin deploy vs. split Vercel + Render** | Zero cross-site cookie issues; strictly `HttpOnly` cookie auth with no `localStorage` token | Frontend and backend deploy/scale as one unit |
| **Stdlib `scrypt` vs. `bcrypt`/`passlib`** | Memory-hard, zero C-extension dependency headaches | CPU-bound on auth endpoints (mitigated by rate limits + Starlette threadpool) |
| **Client-side tool-calling loop vs. backend orchestrator** | Stateless proxy, easy client tools (`open_website`, UI confirm modal), responsive step indicators | Extra client-server round-trips per tool step; server does not assemble prompt/memory |
| **Custom React Markdown renderer vs. `react-markdown`** | Tiny bundle, zero HTML injection surface | Subset of Markdown (no tables/nested lists/blockquotes) |

---

## 9. Honest Limitations & What I Would Improve Next

- **Horizontal scaling**: `InMemoryRateLimiter` and `TTLCache` are single-process. Multi-replica deployments should move both to **Redis** (and/or edge rate limiting).
- **Database migrations**: `Base.metadata.create_all` initializes fresh DBs but won't migrate existing production schemas → add **Alembic**.
- **Semantic memory retrieval**: Memories are bounded to 4,000 chars (newest first) rather than semantically ranked → add **pgvector** embeddings for top-k retrieval.
- **Image storage & pagination**: Base64 images (up to 3 MB) are stored inline in `messages.image_data` and `get_conversation` returns up to 500 messages → move blobs to **S3/R2** with signed URLs and add cursor pagination.
- **Cross-origin auth token storage**: Separate frontend/backend deployments store the Bearer token in `localStorage` (XSS exposure); prefer same-origin cookie deployment whenever possible.
- **Thread timeout cancellation**: `asyncio.wait_for(asyncio.to_thread(fetch_results), timeout=8)` returns `504` on timeout, but Python cannot forcibly stop the underlying blocked `DDGS` worker thread.
- **Code organization & CI**: `App.jsx` orchestrates many concerns (~1,775 lines) and is a good candidate for splitting into `useChat`, `useVoice`, and tab views; add GitHub Actions CI running backend tests, ESLint, `chat.test.mjs`, and Vite build.

---

## 10. High-Likelihood Interview Questions

1. **Trace a request asking for both Tokyo weather and AI news.**
   `handleSend` saves the user message with a client UUID → posts to `/api/v1/proxy/chat` (`stream: true`) → Gemini streams `delta.tool_calls` for both tools → `chatApi.js` reassembles fragmented arguments by `call.index` → `Promise.all` hits `/api/v1/weather` and `/api/v1/news` concurrently (pooled `httpx` + 5-min TTL caches + provider fallbacks) → outputs return as `role: "tool"` → iteration 2 streams the final answer, logs `firstTokenMs`, persists the reply, and triggers chunked TTS if enabled.
2. **How do you prevent SSE chunks split mid-JSON or mid-UTF-8 character from breaking the stream?**
   `TextDecoder(..., { stream: true })`, rolling `buffer`, CRLF normalization, event parsing strictly on `\n\n` boundaries, tail flush on EOF, and `X-Accel-Buffering: no` / `Cache-Control: no-cache, no-transform` on the backend `StreamingResponse`.
3. **How do you protect against XSS, CSRF, command injection, and IDOR?**
   - XSS: React-element Markdown renderer (no `dangerouslySetInnerHTML`) + `http:`/`https:`-only URL checks on frontend and backend.
   - CSRF: `HttpOnly; SameSite=lax` cookie in same-origin mode + `verify_csrf_origin` checking `Origin`, `Sec-Fetch-Site`, and `Referer`.
   - Command injection: opt-in flag (`false` by default) + loopback-only + Windows-only + exact allowlist + `shell=False` + UI confirmation modal.
   - IDOR: every query filters by session-derived `user_id`, returning `404` on mismatch and `409` on cross-user message ID collision.
4. **How do you test this project?**
   - Backend: `python -m unittest test_main.py -v` (isolated temp SQLite DBs, `FakeStreamClient` mocks, 5-thread concurrent `ThreadPoolExecutor` test, auth/isolation/CSRF/XXE/rate-limit/timing/system-command checks).
   - Frontend: `npm run lint`, `node --test chat.test.mjs` (Node native runner + Vite `ssrLoadModule`), and `npm run build`.
