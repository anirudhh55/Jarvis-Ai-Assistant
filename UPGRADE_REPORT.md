# JARVIS upgrade and verification report

## One-time opening approval follow-up (2026-12-24)

After sign-in, the UI now asks once per page session for permission to open websites and, when the local Windows tool is available, installed apps. Once approved, requests open without another confirmation. The permission can be revoked or granted from Settings. The backend resolves app names to installed Start Menu shortcuts, retains built-in actions and the configured executable allowlist, and can open HTTP(S) URLs in the host's default browser to avoid popup blocking on this local setup. Production and proxy access remain blocked for host actions.

Verification: 16 backend tests and 9 frontend tests passed; frontend lint and production build passed. Local shortcut lookup resolved Discord, Notion, Word, VS Code, Chrome, and Blender on this PC. App and website launching were tested with mocked OS calls, so this report does not claim a desktop window was opened during verification.

## Live information and local apps follow-up (2026-12-24)

Weather and news providers were returning data, but Gemini rejected the follow-up answer because its streamed tool call lost `thought_signature` metadata. The frontend now preserves that metadata and distinguishes parallel calls that omit an index. Live Gemini follow-up with a weather result returned HTTP 200. A frontend regression test covers the stream shape.

News country resolution now accepts ISO country names and codes, reports unknown countries clearly, and includes the country name in Google News searches. Live checks returned headlines for Nepal, Ghana, and Japan. Web search now uses `ddgs` with an optional day, week, or month filter. Weather, news, and search responses include retrieval times. The assistant prompt directs time-sensitive questions to the live tools and asks for source links and dates.

The local Windows command tool is enabled in this machine's private `backend/.env` for direct loopback use. Its built-in actions remain allowlisted; `LOCAL_APP_ALLOWLIST_JSON` adds explicitly named absolute `.exe` paths. Production mode and proxy connections reject all local commands. Tests verify allowlisting and refusal conditions; an actual desktop window was not launched during automated verification.

Verification for this follow-up: 15 backend tests passed, 9 frontend tests passed, frontend lint and production build passed, `pip check` found no broken requirements, and `pip-audit` reported no known vulnerabilities. A temporary account called the restarted HTTP API: Tokyo weather succeeded, Nepal news returned eight headlines with country `NP`, and a week-filtered web search returned four sources. The temporary account was deleted. A direct live Gemini tool follow-up also succeeded. These observations supplement the earlier verification below.

## Scope and architecture

The repository already contained an uncommitted React/FastAPI multi-user refactor when this pass began. That work was preserved. The current architecture is a responsive React web client backed by FastAPI, SQLAlchemy, and SQLite for development or PostgreSQL for production. AI and audio requests go through the backend so provider keys stay server-side. Web speech and recording use the requesting browser. The optional Windows host command endpoint is disabled by default and is limited to direct loopback use.

An installable web app is the shared-codebase choice. A browser cannot launch arbitrary local apps or control operating system settings. This project has no native companion app, so local Windows controls are only for single-machine development.

## Findings and fixes

| Finding | Impact | Resolution |
| --- | --- | --- |
| No account deletion | Users could not remove stored personal data | Password-confirmed account deletion, database cascade, cookie removal, and UI confirmation |
| Chat proxy accepted overly large text and arbitrary tool declarations | Excess cost and malformed requests | Text/image limits and an allowlist of tool names and choices |
| Windows command endpoint accepted a forwarded loopback IP when proxy trust was enabled | Potential remote host action if deployed with unsafe configuration | Reject all proxied requests and require direct loopback client and URL host |
| IP rate limits read `X-Forwarded-For` directly | Direct clients could rotate a spoofed header to evade limits | Use the ASGI client address resolved by the trusted server proxy layer |
| Health returned HTTP 200 during database failure | Monitors could treat a broken app as healthy | Return HTTP 503 when the database is unavailable |
| Docker Compose had a fallback database password and insecure cookie default | Unsafe production deployment by default | Require explicit database password and AI key; default to secure cookies |
| Requirements file was UTF-16 | Linux dependency installation could fail | Converted to UTF-8 and verified installation |
| No versioned database migration | Schema upgrades could not be tracked | Added Alembic initial revision and startup migration command |
| Cross-origin token persisted in `localStorage` | Token survived browser restarts and was exposed longer to scripts | Use tab-scoped `sessionStorage`; same-origin still uses `HttpOnly` cookies |
| Concurrent AI tool calls could overwrite a pending confirmation dialog | A confirmation promise could remain unresolved and freeze a response | Run tool calls in sequence, confirm website opens, and resolve dialogs on cancellation |
| Vite favicon and no app manifest | Wrong product identity and reduced installability | Added Jarvis icon files and web app manifest |
| 13 frontend and 4 landing-page npm advisories | Vulnerable build dependencies | Updated lockfiles with `npm audit fix`; both audits now report zero |
| 8 Python advisory entries across AnyIO, Certifi, and Starlette | Vulnerable backend dependencies | Updated compatible pins; `pip-audit` now reports no known vulnerabilities |

## Files

This pass changed backend authentication, schemas, assistant proxy validation, tool restrictions, client-IP handling, health checks, and backend tests under `backend/app/` and `backend/test_main.py`. It added `backend/alembic.ini`, `backend/migrations/`, and the Alembic requirement. It changed `frontend/src/App.jsx`, `frontend/src/components/SettingsDrawer.jsx`, `frontend/src/services/api.js`, `frontend/index.html`, `frontend/public/favicon.svg`, and both web lockfiles. It added installation icons, `frontend/public/manifest.webmanifest`, `frontend/scripts/generate_icons.py`, and `.github/workflows/ci.yml`. It updated `Dockerfile`, `docker-compose.yml`, `.gitignore`, and `README.md`. The previous uncommitted refactor also created or changed many files; see `git status` for the full working-tree inventory. No existing user data was deleted.

## Verification performed

| Check | Result |
| --- | --- |
| Backend integration tests | 14 passed, including account deletion, isolation, spoofed proxy headers, chat limits, and degraded health |
| Frontend unit tests | 8 passed |
| Frontend and landing lint | Passed |
| Frontend and landing production builds | Passed |
| `npm audit --audit-level=moderate` in both web packages | Zero reported vulnerabilities after lockfile updates |
| `pip-audit -r requirements.txt` and `pip check` | No known vulnerabilities or broken requirements |
| Fresh SQLite `alembic upgrade head` and `alembic check` | Passed; no schema drift reported |
| Docker image build | Not run: Docker daemon unavailable in this environment |
| Physical browser and mobile device tests | Not run; feature detection and text fallback are present in code |
| Live Gemini, weather, news, and speech provider calls | Not run; provider keys and device permissions are unavailable in this test environment |

The initial frontend production build was 275.13 kB JavaScript (84.40 kB gzip). After the edits and dependency updates it was 274.31 kB (84.28 kB gzip). This is a bundle-size measurement only; no runtime speed claim is made.

## Platform matrix

| Platform | Text chat | Voice input/output | Install metadata | Native app control |
| --- | --- | --- | --- | --- |
| Windows/macOS/Linux modern browser | Supported with network and backend | Browser-dependent; recorder fallback needs Gemini | Browser-dependent | Windows direct loopback only |
| Android modern browser | Supported with network and backend | Browser and permission dependent | Browser-dependent | Unavailable |
| iOS/iPadOS Safari or other browser | Supported with network and backend | Browser and permission dependent | Browser-dependent | Unavailable |

`SpeechRecognition` has [limited browser availability](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/start). `MediaRecorder` is [widely available](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/MediaRecorder), but available codecs vary. [Installation support varies](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable) by browser and platform. This matrix describes intended capability from the code and web standards, not a completed physical-device test campaign.

## Security and operations limits

- Open registration and a server-paid AI key can be abused at scale. Configure provider spending caps, edge rate limits, and abuse monitoring before a public launch. The current in-process limiter is per instance and does not coordinate replicas.
- The cross-origin frontend mode still exposes its Bearer token to JavaScript for the life of a tab. Prefer the same-origin container deployment with `HttpOnly` cookies.
- Password reset and email verification are not implemented. Account recovery requires an operator process until these are added.
- The initial Alembic downgrade drops tables. For data-bearing upgrades, back up the database and test restore procedures before deployment. Existing databases with the same schema need a one-time `alembic stamp head` after schema inspection.
- The manifest enables browser installation where supported. Chat is online-only; no offline conversation storage or background wake word is provided.
- Automated tests mock external providers. Browser voice, live provider, HTTPS proxy, PostgreSQL, and Docker behavior still need staging verification.
- The Render blueprint is for a demo: its free PostgreSQL database expires after 30 days and has no backups. Use durable storage and a backup plan before accepting real user data.

## Deployment checklist

Set `GEMINI_API_KEY`, `POSTGRES_PASSWORD`, HTTPS, and a persistent PostgreSQL database. Keep `ENABLE_LOCAL_SYSTEM_COMMANDS=false`. Apply migrations, monitor `/api/v1/health`, set up database backups and restore drills, and configure edge abuse controls. Follow the commands and environment table in `README.md`. No public deployment was performed during this pass.
