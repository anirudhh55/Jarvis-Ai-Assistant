# JARVIS — Multi-User AI Personal Assistant

JARVIS is a full-stack, multi-user AI personal assistant powered by a FastAPI backend, SQLAlchemy database (PostgreSQL in production / SQLite in local development), and a responsive React/Vite frontend. Every user signs up with their own private account, conversation history, saved memories, and voice preferences—independent of any single device.

## Key Capabilities

- **Multi-user accounts & secure sessions**: Registration, sign-in, password change, profile updates, active device/session management, and strict per-user data isolation. Passwords use salted memory-hard `scrypt` hashing; session tokens are stored SHA-256 hashed in the database and delivered via `HttpOnly` cookies (with Bearer token support for cross-origin deployments).
- **Account deletion**: Password-confirmed deletion removes the user's account, conversations, messages, memories, preferences, and sessions.
- **Centralized backend & database**: SQLAlchemy 2.x models for `users`, `sessions`, `user_preferences`, `conversations`, `messages`, `memories`, and `app_settings`. Uses pooled HTTP connections and short-lived TTL caching for weather, news, and web search.
- **Natural voice input & output**: Browser `SpeechRecognition` with live interim transcripts, **automatic `MediaRecorder` + server-side Gemini audio transcription fallback** for browsers without Web Speech API (such as Firefox), and sentence-chunked Web Speech TTS with markdown stripping and configurable language, voice, rate, and pitch.
- **AI & live tools (server-side keys only)**: Streaming `gemini-2.5-flash` responses through `/api/v1/proxy/chat`, vision/image analysis (auto-optimized client-side), current weather (Open-Meteo + Nominatim fallback), country-specific news (Google News RSS + optional NewsAPI/NewsData fallbacks), and bounded web search with recent-result filters and clickable sources. Tool results include retrieval times; the Gemini tool-call stream retains the metadata needed for a successful follow-up answer.
- **One-time opening approval**: After sign-in, JARVIS asks once per page session to open websites and, on a direct local Windows connection, installed apps when requested. The setting can be changed in Settings. Local app and diagnostic controls (`execute_system_command`) are **disabled by default** (`ENABLE_LOCAL_SYSTEM_COMMANDS=false`) and require direct loopback access without a proxy. App names are resolved from the Windows Start Menu; additional apps can be named in `LOCAL_APP_ALLOWLIST_JSON` using absolute `.exe` paths. Controls are unavailable in production mode.
- **Install metadata**: A web app manifest and platform icons let supported browsers offer installation. Chat, account access, and transcription require a network connection.
- **Responsive UI**: Works across desktop, tablet, and mobile viewports with a collapsible navigation drawer, toast notifications, in-app confirmation dialogs, streaming cancellation, safe Markdown rendering, and collapsible diagnostic timing logs.

## Scheduled tasks, Live Voice, screen sharing, and Focus Mode

- Open **Upcoming** with the calendar button in the chat toolbar. Use its form or ask in chat, “Remind me in one minute to stretch” or “Every weekday at 8 AM, give me a morning briefing for Mumbai.” The scheduler runs inside the FastAPI service and saves updates to the account even while the browser is closed. Keep the backend running for on-time delivery.
- To enable background browser alerts, run `vapid --gen` in the backend virtual environment, followed by `vapid --applicationServerKey`. Move the generated `private_key.pem` to a private path outside the repository and use that absolute path for `WEB_PUSH_PRIVATE_KEY`. Set `WEB_PUSH_PUBLIC_KEY` to the application server key and `WEB_PUSH_SUBJECT` to `mailto:` followed by your contact email. Restart the backend and select **Enable browser push** under **Upcoming** over HTTPS or localhost. Alerts direct the user to Upcoming, where reminder and calendar details are visible after sign-in.
- For Google Calendar, enable the Calendar API in your Google Cloud project and create an OAuth **Web application** client. Register the frontend URL, including its trailing slash, as the exact redirect URI. Set `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`, and `GOOGLE_CALENDAR_REDIRECT_URI`. Generate `CALENDAR_ENCRYPTION_KEY` with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Restart the backend and select **Connect Google Calendar** under **Upcoming**. Briefings read events from the connected account’s primary calendar.
- **Live Voice** uses the configured Gemini key and `GEMINI_LIVE_MODEL`, with a 15-minute session limit. It can use a target picked with **Screen Explainer**. Desktop frames and the Live Voice session transcript are excluded from JARVIS conversation history.
- **Windows Focus Mode** uses local app permissions. Set `FOCUS_APP` to an installed app and `FOCUS_DASHBOARD_URL` to the project website to open. Use a direct localhost connection with `ENABLE_LOCAL_SYSTEM_COMMANDS=true`, approve opening, then choose **Start focus** in Upcoming or ask “Start focus mode for 45 minutes.” The timer continues on the backend and each launch reports its own result.

## Projects, routines, Calendar actions, and Screen Guide

- Open **Workspaces** from the folder button. **Projects** keep their chats, saved context, and PDFs together. Open a project chat to get document answers with file names and page numbers. Upload unlocked PDFs with selectable text, up to 5 MB and 60 pages per file. Jarvis stores the extracted text for retrieval.
- In **Routines**, save ordered app, website, and timer steps. Run a routine from the panel or ask Jarvis by name. Review the saved steps before starting. App and website steps require local Windows app-opening permission. Timer-only routines also run on the web.
- In **Calendar**, enable Calendar actions after configuring the Google OAuth integration. Jarvis can offer free slots on your primary calendar and draft an event. Review the exact date, time, and guests before sending invitations. Existing read-only connections can be upgraded from the Calendar panel.
- Enable **Hinglish voice and replies** in Settings to use Hindi–English code-switching for voice commands and replies. The standard microphone uses Gemini transcription when browser recording is available.

### Point at an item in any Windows app

Open **Screen Explainer** and enable it. Hover over a word for its meaning in context, over a photo or chart for what it shows, or over a control for what it does. Highlight text with the mouse or keyboard to explain a whole passage. A tooltip displays the explanation as **Read aloud** speaks it. Jarvis uses the exact word exposed by Windows when available. For visual targets, it uses a marked close-up and surrounding context, including the visible image when Windows provides its bounds. **Shift+F8** explains the item under the pointer, including when **Explain on hover** is off. **Shift+F9** stops the session. With Live Voice open, you can ask about the pinned target aloud.

Screen Explainer preloads a local English dictionary for many words with one meaning. Jarvis uses Gemini for ambiguous words, Hinglish, and new images. Explanations are cached for the active session. The dictionary uses Princeton University's WordNet 3.0 and includes its license in the bundled `screen-words.json`.

On the [live Jarvis site](https://jarvis-ai-assistant-eta-three.vercel.app), install the Windows companion once using **Download Windows installer** in **Screen Explainer**. Click **Enable Screen Explainer** in Chrome or Edge, allow local network access if prompted, and approve the first connection in Windows. If the companion has closed, use **Open installed companion** in Jarvis or start it from the Windows Start menu. Uninstalling the companion removes its saved Windows approval.

For localhost or another hosted domain, open **Manual companion setup** for `jarvis-desktop.py`. Install the screen and accessibility libraries with `py -m pip install Pillow comtypes`. Run `py jarvis-desktop.py --trust-local-origin` on localhost port 8000 or 5173, or `py jarvis-desktop.py --origin https://your-jarvis.example` with the exact hosted origin. Enter the pairing code displayed by the Python companion when prompted.

To build the installer on Windows, use Python 3.13 and Inno Setup 6. Run `frontend/scripts/build_windows_installer.ps1 -Compiler 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'`. GitHub Actions verifies the installed runtime before publishing an installer for a `screen-explainer-v*` tag.

## Architecture

```
backend/
  main.py                 # FastAPI app, security headers, lifespan, SPA static serving
  app/
    config.py             # Environment-based configuration
    database.py           # SQLAlchemy engine (SQLite WAL / PostgreSQL pool)
    models.py             # Database schema
    migrations/           # Alembic initial schema and future revisions
    schemas.py            # Pydantic v2 validation schemas
    security.py           # scrypt hashing, session tokens, CSRF origin check, rate limiter
    http_client.py        # Pooled httpx.AsyncClient + bounded TTL caches
    deps.py               # DB & authenticated session dependencies
    routers/              # auth, preferences, conversations, memories, assistant, tools, settings
  test_main.py            # Unit & multi-user isolation integration tests
frontend/
  src/
    App.jsx               # Authenticated workspace orchestrator
    chatApi.js            # Streaming SSE chat + tool API helpers
    services/api.js       # Centralized authenticated API client
    services/voice.js     # STT + fallback transcription + chunked TTS engine
    components/           # AuthScreen, MessageBubble, SettingsDrawer, ConfirmModal, ToastContainer
  chat.test.mjs           # Frontend streaming/tool/voice unit tests
Dockerfile                # Single-container production build (SPA + FastAPI)
docker-compose.yml        # App + PostgreSQL 16 stack
render.yaml               # One-click Render deployment blueprint
.github/workflows/ci.yml  # Backend, frontend, landing page, migration and audit checks
```

## Run Locally

1. Install **Python 3.10+** and **Node.js 22.18+**.
2. Configure backend secrets:
   ```bash
   cd backend
   cp .env.example .env
   # Set GEMINI_API_KEY in backend/.env
   ```
3. Start the FastAPI backend (SQLite database is created automatically at `backend/data/jarvis.db`):
   ```bash
   cd backend
   python -m venv .venv
   # Activate .venv, then:
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```
4. Start the React/Vite frontend:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
5. Open `http://localhost:5173`, create an account, and sign in.

No API keys are ever placed in `frontend/.env` or client bundles.

## Public Production Deployment

### Option A: Single-container deployment (Recommended — Docker / Render / Railway / Fly.io)
Serving the built SPA and API from the same origin lets browsers use secure `HttpOnly; SameSite=Lax` cookies automatically with no cross-site cookie issues.

- **Render demo**: Push this repo to GitHub, connect it to Render using `render.yaml`, set `GEMINI_API_KEY`, and deploy. The blueprint uses free compute and database plans for a portfolio demo. [Render's free PostgreSQL database expires after 30 days and has no backups](https://render.com/docs/free); use a persistent paid or self-hosted database before storing real user data.
- **Docker Compose (self-hosted VPS)**:
  ```bash
  export GEMINI_API_KEY="your-key"
  export POSTGRES_PASSWORD="strong-db-password"
  export CORS_ORIGINS="https://your-domain.com"
  export COOKIE_SECURE="true"
  docker compose up -d --build
  ```
  Place an HTTPS reverse proxy in front of port 8000. `POSTGRES_PASSWORD` and `GEMINI_API_KEY` are required. `COOKIE_SECURE` defaults to `true`; set it to `false` only for local HTTP testing. Back up PostgreSQL before each upgrade. The container applies Alembic migrations before starting the API.

### Option B: Separate Frontend and Backend
1. Deploy `backend/` with `DATABASE_URL` pointing to PostgreSQL, `GEMINI_API_KEY`, `ENV=production`, and `CORS_ORIGINS=https://your-frontend.vercel.app`.
2. Deploy `frontend/` on Vercel with `VITE_API_BASE_URL=https://your-backend-domain`. The client sends Bearer tokens from tab-scoped `sessionStorage` when running cross-origin. Same-origin deployment is preferred because it uses `HttpOnly` cookies.

For a Vercel backend, use a separate FastAPI project with `backend/` as its root directory. Connect a PostgreSQL database to Production and set a random `CRON_SECRET` on the API project. The production build applies Alembic migrations and initializes default settings before serving requests. Vercel checks for due reminders and briefings every 15 minutes, so their delivery can be delayed until a scheduled run.

### Existing databases and rollback

New databases are created by `alembic upgrade head`. For a database created by an earlier version of this project, first back it up and compare its schema to the current models. If the schema already matches, run `alembic stamp head` once, then use `alembic upgrade head` for later releases. Do not stamp a database with a different schema. Restoring a database backup is the rollback method for a migration that changes user data; `alembic downgrade base` for the initial revision drops all tables.

### Environment variables

| Variable | Use |
| --- | --- |
| `DATABASE_URL` | PostgreSQL URL in production; omitted for local SQLite |
| `GEMINI_API_KEY` | Required for chat, image analysis, and audio transcription; provider usage may incur cost |
| `GEMINI_MODEL`, `ALLOWED_MODELS` | Default and allowed AI models |
| `ENV`, `CORS_ORIGINS` | Production mode and comma-separated trusted frontend origins |
| `COOKIE_SECURE`, `COOKIE_SAMESITE`, `SESSION_TTL_HOURS` | Session cookie policy |
| `RATE_LIMIT_AUTH_PER_MIN`, `RATE_LIMIT_CHAT_PER_MIN`, `RATE_LIMIT_TOOLS_PER_MIN` | In-process request limits |
| `NEWSAPI_API_KEY`, `NEWSDATA_API_KEY` | Optional news providers; Google News RSS fallback needs no key |
| `ENABLE_LOCAL_SYSTEM_COMMANDS` | Leave `false` on public or proxied servers |
| `LOCAL_APP_ALLOWLIST_JSON` | Optional map of local app names to absolute Windows `.exe` paths; direct loopback development only |
| `VITE_API_BASE_URL` | Frontend only: backend origin when separately hosted; never put secrets here |

The full safe template is [backend/.env.example](backend/.env.example). Keep real credentials outside version control.
To regenerate the committed installation icons after changing the design, install Pillow and run `python frontend/scripts/generate_icons.py`.

### API overview

All private routes require a session cookie or Bearer token. `GET /api/v1/health` and `GET /api/v1/settings` are public. Auth routes are under `/api/v1/auth`: `POST /register`, `POST /login`, `POST /logout`, `GET/PATCH/DELETE /me`, `POST /change-password`, and session listing/revocation. Private data routes are `/api/v1/preferences`, `/api/v1/conversations`, and `/api/v1/memories`. AI and information routes are `/api/v1/proxy/chat`, `/api/v1/audio/transcribe`, `/api/v1/search`, `/api/v1/weather`, and `/api/v1/news`. In development, request schemas are available at `/docs`.

### Platform support and limits

The responsive web app runs on Windows, macOS, Linux, Android, iOS, and tablets in modern browsers. Text chat is the common baseline. Voice input uses browser speech recognition when available and a consent-based recorder/transcription fallback when supported; microphone access needs HTTPS or localhost and permission. Voice output depends on available system voices. Installation prompts vary by browser and operating system. Native app launching is limited to direct, local Windows use with explicit server opt-in and UI confirmation; it is unavailable in public web deployments. There is no background wake word, offline chat, email verification, password recovery, or native mobile app.

### Operations and troubleshooting

- If chat or transcription says the AI key is missing, set `GEMINI_API_KEY` on the backend and restart it.
- If login works locally but fails behind HTTPS, check `COOKIE_SECURE`, proxy HTTPS forwarding, and the same-origin or CORS configuration.
- If the health endpoint returns HTTP 503, check the database connection and migration status.
- If voice input is unavailable, grant microphone permission, use HTTPS or localhost, or type in the chat. The transcription fallback needs a configured Gemini key.
- If local app opening is unavailable, run the backend on the same Windows PC as the browser, bind it to `127.0.0.1`, set `ENABLE_LOCAL_SYSTEM_COMMANDS=true` in `backend/.env`, restart the backend, and refresh the page. Approve the opening prompt after sign-in. JARVIS can then open installed Start Menu apps by name, plus built-in actions such as Calculator, Notepad, Paint, and File Explorer, without asking again during that page session. For apps without a Start Menu shortcut, set `LOCAL_APP_ALLOWLIST_JSON` to a JSON object mapping the app name to its absolute `.exe` path. You can revoke opening in Settings. Websites open in the host's default browser on a direct local Windows connection; other browsers may block automatic tabs and show a clickable link instead.
- Live answers depend on the upstream provider. Weather and news are cached briefly; ask the assistant to use web search for other recent facts. Check the source link and retrieval time for time-sensitive decisions.
- For multiple backend replicas, use a shared rate limiter and a PostgreSQL connection pool sized for the database. The current limiter is in process only.
- Back up PostgreSQL with your host's managed backup service or `pg_dump` on a schedule; test restores before relying on them. Monitor `/api/v1/health` and container logs. Do not log raw conversations or API keys.

## Running Tests & Checks

```bash
# Backend tests (auth, multi-user isolation, streaming, tools, rate limits, fallback STT)
cd backend
python -m unittest test_main.py -v
python -m pip install pip-audit
python -m pip_audit -r requirements.txt

# Frontend lint, unit tests, and production build
cd frontend
npm run lint
node --test chat.test.mjs
npm run build

# Dependency security checks for both web packages
npm audit --audit-level=moderate
```
