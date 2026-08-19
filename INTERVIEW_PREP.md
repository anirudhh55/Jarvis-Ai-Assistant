# JARVIS AI Assistant - Technical Interview Preparation

## 1. Elevator Pitch

JARVIS is a browser-based AI personal assistant inspired by Iron Man's assistant, but implemented as a practical local productivity tool. It lets a user chat by text or voice, ask for real-time weather and news, upload an image for multimodal reasoning, open websites, and trigger controlled local system actions through a FastAPI backend.

The problem it solves is that most chatbots are isolated from the user's actual workflow. They can answer questions, but they cannot easily interact with local tools, fetch live utility data, or provide a voice-first assistant experience. I built JARVIS to explore how an LLM can become an agent: it reasons over the request, chooses a tool when needed, executes it, and summarizes the result back to the user.

The target users are students, developers, and power users who want a local AI dashboard for quick actions, information retrieval, and experimentation with AI tool-calling. It is useful because it combines conversational AI, speech recognition, browser speech synthesis, real-time APIs, multimodal input, and local automation in one interface.

## 2. Motivation

I chose this project because AI assistants are a strong way to demonstrate full-stack development plus applied AI. Existing chatbot demos usually stop at simple text generation, while desktop assistants often lack a modern web UI or strong LLM reasoning. I wanted a project that showed React state management, API integration, backend security boundaries, tool-calling, and real-time UX feedback.

The inspiration was to build a personal productivity assistant that feels interactive rather than static. The project gave me a chance to understand how a frontend, backend, external LLM, and external data services coordinate.

## 3. Requirement Gathering

Functional requirements:
- User can send text commands.
- User can speak commands using browser speech recognition.
- Assistant can respond through text and browser speech synthesis.
- Assistant can call tools for weather, news, website opening, and local system commands.
- User can upload an image and include it in the LLM request.
- UI shows chat history, memory facts, and diagnostic logs.
- Backend exposes APIs for command execution, news retrieval, health check, and optional LLM proxying.

Non-functional requirements:
- Low-latency chat experience.
- Clear loading and error states.
- Environment-based API key configuration.
- Backend CORS protection for local frontend origins.
- Timeout handling for system commands and external API calls.
- Responsive UI for desktop and smaller screens.

Assumptions:
- The app runs locally during development.
- The frontend uses `VITE_GEMINI_API_KEY` or the backend proxy uses `GEMINI_API_KEY`.
- The backend runs at `localhost:8000`.
- The frontend runs at Vite's default `localhost:5173`.
- Speech APIs depend on browser support.

Constraints:
- Gemini free-tier rate limits can affect usage.
- Browser speech recognition is not equally supported everywhere.
- Local system command execution is powerful and must be secured before production.
- Current memory is frontend state, not persistent database storage.

## 4. System Architecture

High-level architecture:

```text
User
  |
  v
React + Vite Frontend
  |
  |-- direct Gemini OpenAI-compatible Chat API call
  |-- direct wttr.in weather API call
  |
  v
FastAPI Backend
  |
  |-- /api/v1/news -> NewsAPI / NewsData.io
  |-- /api/v1/system/execute -> local OS command execution
  |-- /api/v1/proxy/chat -> Gemini proxy
  |
  v
External APIs / Local System
  |
  v
Response rendered in chat UI + optional speech output
```

Arrow explanation:
- User to React: user gives input through text, microphone, or image upload.
- React to Gemini: frontend builds a chat payload with recent conversation, memory context, tool definitions, and optional image data.
- Gemini to React: Gemini either returns a normal answer or tool calls.
- React to FastAPI: when Gemini asks for news or system command execution, React calls backend APIs.
- React to wttr.in: weather is fetched directly from a public weather endpoint.
- FastAPI to external APIs: backend fetches latest news using configured keys.
- FastAPI to local system: backend uses `subprocess.run` with timeout to execute commands.
- Response to frontend: tool output is appended to the LLM conversation and summarized for the user.
- Frontend to user: answer appears in chat, logs update, and speech synthesis reads the response.

## 5. Ideal Folder Structure

```text
Jarvis/
  frontend/
    src/
      components/
      hooks/
      services/
      utils/
      App.jsx
      main.jsx
    public/
    package.json
  backend/
    main.py
    routes/
    schemas/
    services/
    config/
    tests/
  README.md
  INTERVIEW_PREP.md
```

Purpose:
- `frontend/src/components`: reusable UI pieces such as ChatWindow, Sidebar, MemoryPanel.
- `frontend/src/hooks`: custom hooks for speech recognition, chat orchestration, and auto-scroll.
- `frontend/src/services`: API clients for Gemini, backend, weather, and news.
- `frontend/src/utils`: formatting helpers such as date formatting and markdown cleanup.
- `backend/routes`: route-level API definitions.
- `backend/schemas`: Pydantic request and response models.
- `backend/services`: command execution, news fetching, and LLM proxy logic.
- `backend/config`: environment and settings loading.
- `backend/tests`: API and service tests.

## 6. Database Design

Current implementation: no persistent database is used. Memory facts are kept in React state. In an interview, be honest: "The current version uses in-memory frontend state for demo speed. For production, I would persist conversations and memories."

Production database choice:
- MongoDB is a good fit because chat messages, memory facts, tool calls, and multimodal metadata are naturally document-shaped.
- PostgreSQL is also strong if the project needs relational analytics, user accounts, and audit trails.

Suggested MongoDB collections:

`users`
- `_id`: ObjectId primary key.
- `name`, `email`, `passwordHash`, `role`, `createdAt`.
- Index: unique `email`.

`conversations`
- `_id`, `userId`, `title`, `createdAt`, `updatedAt`.
- Index: `userId`, `updatedAt`.

`messages`
- `_id`, `conversationId`, `role`, `content`, `imageUrl`, `toolCalls`, `createdAt`.
- Index: `conversationId`, `createdAt`.

`memories`
- `_id`, `userId`, `fact`, `category`, `confidence`, `sourceMessageId`, `createdAt`.
- Index: `userId`, `category`.

`command_audit_logs`
- `_id`, `userId`, `command`, `status`, `stdout`, `stderr`, `createdAt`.
- Index: `userId`, `createdAt`.

Database interview questions:
- Why not store everything in frontend state? Because data disappears on refresh and cannot support multi-device usage.
- Why MongoDB? Flexible schema for messages and tool metadata.
- How would you prevent duplicate memories? Use semantic similarity or a normalized text hash.
- How would you search old conversations? Text indexes or vector embeddings.

## 7. API Design

`GET /`
- Purpose: health check.
- Response: status, system name, module status.
- Errors: usually none unless server is down.
- Status codes: `200`.

`POST /api/v1/system/execute`
- Purpose: execute a local system command.
- Request: `{ "command": "start chrome" }`.
- Response: `{ "status": "success", "stdout": "", "stderr": "", "exit_code": 0 }`.
- Validation: command is required and non-empty.
- Errors: `400` empty command, `408` timeout, `500` execution error.
- Production note: should use strict allowlist and user confirmation for risky actions.

`GET /api/v1/news?topic=AI&country=India`
- Purpose: fetch current news.
- Request: query params `topic`, `country`.
- Response: `{ "status": "success", "news": [...] }`.
- Validation: optional topic/country normalization.
- Errors: API key missing, external rate limit, no results.
- Status codes: current app returns error body with `200`; production should use `4xx/5xx` appropriately.

`POST /api/v1/proxy/chat`
- Purpose: proxy Gemini calls so API keys need not be exposed in browser code.
- Request: `{ "model": "...", "messages": [...], "max_tokens": 1500 }`.
- Response: Gemini-compatible response.
- Validation: token exists, message list is valid.
- Errors: `400` missing token, `500` proxy failure.

## 8. Complete Workflow

1. User opens the frontend.
2. React initializes chat state, memory state, logs, active tab, microphone state, and speech synthesis settings.
3. User types a query, speaks a query, or uploads an image.
4. `handleSend` creates a user message and updates UI immediately.
5. Frontend builds a Gemini payload with system prompt, recent conversation, memory context, tool definitions, and image data if present.
6. Gemini returns either a direct response or one or more tool calls.
7. For weather, frontend calls `wttr.in` and formats current conditions.
8. For news, frontend calls FastAPI `/api/v1/news`; backend calls NewsAPI or NewsData.io and normalizes articles.
9. For system commands, frontend calls FastAPI `/api/v1/system/execute`; backend executes the command with timeout.
10. Tool results are appended back into the model conversation.
11. Gemini generates a final natural-language response.
12. React appends the assistant message, updates logs, stops loading, scrolls to bottom, and optionally reads the response aloud.

## 9. Technology Choices

React over Angular:
- React is lightweight, component-based, and quick for interactive UIs.
- Angular gives more built-in structure but is heavier for a single-page assistant.

Vite over Create React App:
- Vite has faster dev startup and modern build tooling.

FastAPI over Flask:
- FastAPI gives Pydantic validation, async support, automatic docs, and cleaner API typing.
- Flask is simpler but requires more manual validation.

Gemini 2.0 Flash:
- Good for low-latency reasoning and tool-calling style workflows.
- Trade-off: rate limits and external dependency.

MongoDB for future storage:
- Natural fit for chat documents and tool-call metadata.
- Trade-off: relational joins and strict constraints are weaker than PostgreSQL.

JWT for future authentication:
- Stateless and scalable.
- Trade-off: token revocation and secure storage need careful design.

Browser Web Speech APIs:
- No extra backend voice infrastructure.
- Trade-off: browser compatibility and permission handling.

## 10. Implementation Details

Chat orchestration:
- `messages` stores user and assistant chat turns.
- `handleSend` manages optimistic UI update, request construction, LLM call loop, tool execution, and final response rendering.
- The app keeps only the latest messages in the prompt to control token usage.

Tool calling:
- Tools are defined in `jarvisTools`.
- Gemini can choose `get_weather`, `get_news`, `execute_system_command`, or `open_website`.
- The frontend maps each model tool call to a real JS function or backend endpoint.
- Tool output is sent back as `role: "tool"` so the model can produce a final answer.

Voice input:
- Uses `SpeechRecognition` or `webkitSpeechRecognition`.
- Captures final transcript and passes it to `handleSend`.
- Handles errors in diagnostic logs.

Voice output:
- Uses `SpeechSynthesisUtterance`.
- Chooses an English voice when available.
- Strips markdown symbols before speaking.

Vision input:
- File input reads image with `FileReader`.
- Image is converted to Data URL.
- Payload sends multimodal `text` plus `image_url` content to Gemini.

Memory panel:
- Current memory is state-based.
- `extractFacts` shows the intended design for autonomous fact extraction, though it should be wired into the post-response flow and persisted in a database for production.

Backend command execution:
- FastAPI validates a command body.
- Commands are converted for Windows app launching.
- `subprocess.run` executes with capture and a 10-second timeout.

News service:
- Backend first tries NewsAPI if configured.
- Falls back to NewsData.io.
- Normalizes source, title, URL, and publish date.

## 11. Challenges Faced

Challenge: handling tool-call loops.
- Root cause: LLMs may return tool calls instead of final text.
- Debugging: inspected response shape and added a loop with max attempts.
- Solution: append assistant tool-call message, execute tools, append tool results, then ask model again.
- Learning: agent systems need orchestration, not just one API call.

Challenge: browser speech support.
- Root cause: Web Speech APIs vary by browser.
- Debugging: checked feature availability and error events.
- Solution: graceful fallback with log warnings.
- Learning: browser APIs need capability detection.

Challenge: local command execution safety.
- Root cause: giving an AI ability to run commands can be dangerous.
- Debugging: reviewed subprocess behavior, timeout risks, and command formats.
- Solution: timeout and command normalization in demo; production would need allowlists, confirmations, and audit logs.
- Learning: AI tool access must be constrained.

Challenge: API rate limits.
- Root cause: Gemini free-tier limits and external news/weather limits.
- Debugging: handled `429` responses explicitly.
- Solution: show user-friendly rate limit messages.
- Learning: external API reliability must be designed into UX.

## 12. Optimization

Frontend:
- Keep only recent conversation in model prompt.
- Use loading states to avoid duplicate sends.
- Lazy-load heavier panels if app grows.
- Memoize derived memory context if memory becomes large.

Backend:
- Use async `httpx` for external calls.
- Add caching for news and weather with TTL.
- Add structured logging and request IDs.
- Move command execution to a controlled service layer.

Database:
- Index `userId`, `conversationId`, and timestamps.
- Archive old chat messages.
- Use vector search only for semantic memory, not every query.

API:
- Use timeouts.
- Normalize external API responses.
- Add retry with backoff for transient failures.

## 13. Security

Current security concerns:
- Frontend API key exposure if `VITE_GEMINI_API_KEY` is used.
- Backend command execution is too permissive for production.
- No user authentication yet.

Production security plan:
- Move LLM calls fully behind backend proxy.
- Store secrets only in backend environment variables.
- Add login with password hashing using bcrypt or Argon2.
- Use JWT access token plus refresh token rotation.
- Validate all API inputs with Pydantic.
- Use strict command allowlist and confirmation prompts.
- Sanitize rendered markdown to prevent XSS.
- Use HTTPS in production.
- Add audit logs for command execution.
- Use CORS only for trusted origins.
- Add rate limiting.

JWT cross-question answer:
- JWT is good for stateless APIs, but I would store access tokens in memory and refresh tokens in secure, HttpOnly cookies. I would use short expiry, refresh rotation, and revoke refresh tokens on logout.

## 14. Scalability

For 10 users, the local architecture is fine.

For 1 million users:
- Put React frontend on CDN via Vercel/Netlify/S3 + CloudFront.
- Deploy FastAPI behind a load balancer.
- Run multiple backend replicas in Docker/Kubernetes.
- Store conversations and memory in MongoDB Atlas or PostgreSQL.
- Use Redis for caching news/weather and rate-limit counters.
- Use a queue like RabbitMQ/SQS/Kafka for long-running tasks.
- Add observability with logs, metrics, and traces.
- Separate services: chat orchestration, user service, memory service, tool execution service.
- Use read replicas and sharding when database load grows.
- Move local command execution out of public production or keep it only in a local desktop agent.

## 15. Deployment

Development:
- Frontend: `npm install`, `npm run dev`.
- Backend: create virtual environment, install FastAPI/httpx/python-dotenv/uvicorn, run `uvicorn main:app --reload --port 8000`.

Testing:
- Run frontend lint/build.
- Test backend routes using pytest or API clients.
- Mock external APIs.

Production:
- Frontend on Vercel/Netlify.
- Backend on Render/Railway/AWS/Azure.
- Secrets in environment variables.
- Dockerize backend.
- CI/CD with GitHub Actions.
- Add health checks, logging, and error alerts.

## 16. Future Improvements

- Persistent user accounts and conversation history.
- Database-backed long-term memory.
- Secure command allowlist with user approval.
- Streaming model responses.
- Markdown rendering with sanitization.
- Calendar/email integrations.
- Vector memory search.
- Role-based access for admin settings.
- Better voice wake-word flow.
- Desktop companion app for safer local automation.

## 17. STAR Story

Situation: I wanted to build more than a normal chatbot and show how an AI assistant can use external tools.

Task: My goal was to create a full-stack assistant that supports chat, voice, image input, real-time data, and local actions.

Action: I built a React + Vite frontend with chat state, speech recognition, speech synthesis, and a JARVIS-style dashboard. I integrated Gemini's OpenAI-compatible chat API with tool definitions, then added a FastAPI backend for news and system command execution. I handled tool-call loops, external API errors, CORS, and command timeouts.

Result: The result is an interactive AI assistant that can reason, invoke tools, summarize results, and provide a polished user experience. The project helped me understand LLM orchestration, API design, frontend state management, and security trade-offs.

## 18. Recruiter-Friendly Explanation

I built a web-based AI assistant similar to JARVIS. A user can talk to it or type commands, and it can answer questions, fetch weather and news, understand uploaded images, speak responses, open websites, and interact with local applications through a backend. The project shows my ability to build a complete product experience using React, FastAPI, external APIs, and AI model integration.

## 19. Technical Deep Dive Questions

Easy:
1. What problem does the project solve?
   - Ideal answer: It turns a chatbot into an assistant that can use tools and interact with the user's workflow.
2. What is the frontend built with?
   - Ideal answer: React with Vite, lucide-react icons, and utility classes for styling.
3. What is the backend built with?
   - Ideal answer: Python FastAPI with Pydantic models, CORS middleware, and httpx for external APIs.

Medium:
4. How does tool-calling work?
   - Ideal answer: The frontend sends tool definitions to Gemini. If Gemini returns a tool call, the app executes the matching function/API and sends the tool result back to Gemini for a final answer.
5. Why use a backend for system commands?
   - Ideal answer: Browsers cannot execute local OS commands directly, and a backend can validate, log, timeout, and restrict actions.
6. How would you persist memory?
   - Ideal answer: Store extracted facts in a `memories` collection/table linked to a user and source message.

Hard:
7. What is the biggest security issue?
   - Ideal answer: Local command execution and frontend API key exposure. I would move LLM calls to backend and add command allowlists, user confirmation, and audit logs.
8. How do you prevent prompt injection from forcing dangerous tool calls?
   - Ideal answer: Tool authorization should live outside the LLM. The backend must validate allowed commands and require confirmation for sensitive actions.
9. How would you scale chat orchestration?
   - Ideal answer: Stateless backend replicas, Redis for rate limiting/cache, database for history, queues for long tasks, and streaming responses.

Very hard:
10. How would you design a safe local desktop agent?
    - Ideal answer: A local signed agent with scoped permissions, command policies, explicit confirmations, audit logs, sandboxing, and a secure channel to the web app.
11. How would you implement semantic memory?
    - Ideal answer: Extract facts, deduplicate, embed memory text, store vectors with metadata, retrieve top relevant memories per prompt, and let users edit/delete memories.
12. How would you test agent behavior?
    - Ideal answer: Unit test tool handlers, mock LLM responses, run contract tests for tool-call schemas, integration test full tool loops, and add adversarial prompt-injection tests.

## 20. Follow-Up Interview Questions

Format: Question | Why interviewer asks | Ideal answer | Common mistake | Cross-question

### Project Overview
1. What is JARVIS? | Checks clarity | A full-stack AI assistant with chat, voice, tools, image input, and local automation | Calling it only a chatbot | What makes it agentic?
2. Why did you build it? | Checks motivation | To learn practical LLM orchestration and local productivity automation | Saying "because AI is trending" | What did you learn technically?
3. Who uses it? | Product thinking | Students, developers, power users | Saying everyone | Which user workflow is most valuable?
4. What is the core feature? | Prioritization | Tool-augmented AI conversation | Listing UI colors | Which feature was hardest?
5. What is currently not production-ready? | Honesty | command execution, auth, persistence, API key exposure | Overclaiming | How would you fix it?

### Architecture
6. Explain the architecture. | System thinking | React frontend, Gemini API, FastAPI backend, external APIs/local OS | Vague boxes | Why split frontend/backend?
7. Why does the backend exist? | Boundary understanding | secure proxy, command execution, news aggregation | "Because every app needs backend" | What can stay frontend-only?
8. How does data flow for news? | API flow | user -> Gemini tool call -> frontend -> FastAPI -> news APIs -> model summary | Skipping tool result loop | What if NewsAPI fails?
9. How does image input flow? | Multimodal understanding | FileReader creates Data URL sent as image_url content | Saying image is stored in DB | How would you store images?
10. How are logs generated? | UX/debugging | frontend state appends diagnostic entries | Calling them server logs | How would server logs differ?

### Frontend
11. Why React? | Tech choice | fast interactive component state and ecosystem | "It is easy" only | Why not Angular?
12. What state does App manage? | Code familiarity | tabs, messages, input, listening, processing, logs, memories, audio, image | Missing key states | Which state should become global?
13. How does auto-scroll work? | React hooks | `useRef` and `useEffect` on messages/logs | DOM manipulation everywhere | What are ref risks?
14. How is voice input implemented? | Browser APIs | Web Speech Recognition with event handlers | Saying Gemini transcribes | Browser support?
15. How is voice output implemented? | Browser APIs | SpeechSynthesisUtterance | Saying backend audio stream | How improve voice quality?
16. How does image upload work? | File handling | FileReader to Data URL | Sending file path | Why not send file path?
17. How are loading states handled? | UX robustness | `isProcessing` disables send and shows spinner | No duplicate handling | Race conditions?
18. What is a frontend optimization? | Performance | trim prompt history, memoize derived data, split components | "Use faster laptop" | How measure?

### Backend
19. Why FastAPI? | Backend choice | validation, async, docs, clean APIs | "Python is easy" only | Why not Flask?
20. What does Pydantic do? | Validation | request schema validation | Confusing with ORM | What validation is missing?
21. Why CORS? | Web security | allows frontend origin to call backend | "Fixes all security" | Production CORS?
22. How are external calls made? | Async I/O | `httpx.AsyncClient` | Blocking calls everywhere | Timeout strategy?
23. How does command execution work? | Backend internals | `subprocess.run`, shell, capture, timeout | Ignoring risk | Why is shell risky?
24. What backend modules would you create? | Maintainability | routes, services, schemas, config, tests | One huge file forever | How would you refactor?

### Database
25. Does the project use a DB now? | Honesty | no, memory is frontend state | Claiming MongoDB exists | What would you add?
26. Which DB would you choose? | Design | MongoDB for flexible chat docs or Postgres for relational needs | Choosing without tradeoff | When Postgres wins?
27. How model conversations? | Schema design | users, conversations, messages, memories | One giant user document | Indexes?
28. How avoid duplicate memories? | Data quality | hash, normalization, semantic similarity | Store everything | How handle wrong memory?
29. How search history? | Retrieval design | text index/vector search by user | scan all docs | Cost concerns?

### Authentication
30. Is auth implemented? | Honesty | no, future improvement | Pretending JWT exists | How add it?
31. Why JWT? | Auth design | stateless access tokens | "Most secure always" | Why not sessions?
32. Where store tokens? | Security | access in memory, refresh in HttpOnly secure cookie | localStorage blindly | XSS impact?
33. How hash passwords? | Basic security | bcrypt/Argon2 with salts | encryption reversible | Forgot password?
34. What is authorization? | Security concepts | checking allowed actions after identity | same as authentication | Role examples?

### APIs
35. Explain `/api/v1/news`. | Endpoint familiarity | normalizes external news providers | It scrapes websites | How handle rate limit?
36. Explain `/api/v1/system/execute`. | Risk awareness | executes local command with timeout | Safe because frontend calls it | Add allowlist?
37. Explain `/api/v1/proxy/chat`. | Secret management | backend proxy for Gemini calls | Duplicate of frontend only | Why prefer proxy?
38. What status codes matter? | API maturity | 200, 400, 408, 500 | Always 200 | Current improvement?
39. How validate API input? | Robustness | Pydantic and custom validators | Trust frontend | Example bad input?

### Optimization
40. How reduce LLM cost? | Cost awareness | trim history, cache, smaller model, summarize context | Remove AI | Token budget?
41. How cache weather/news? | Performance | Redis TTL per query | Cache forever | Stale data?
42. How optimize UI rendering? | React perf | component split, memoization, virtualization for long chats | Premature optimization | Profiling?
43. How optimize backend I/O? | Scalability | async clients, timeouts, retries | More threads only | Backoff?
44. How handle large images? | Performance | resize/compress before sending | send original always | Quality tradeoff?

### Security
45. Biggest vulnerability? | Risk detection | command execution and exposed API key | "No vulnerability" | Mitigation?
46. What is prompt injection? | AI security | user tries to override instructions/tools | Confusing with SQLi | Defense?
47. How prevent XSS? | Web security | sanitize markdown, avoid dangerous HTML | React always enough | Markdown renderer?
48. How prevent CSRF? | Web security | SameSite cookies, CSRF tokens for cookie auth | JWT ignores all | When relevant?
49. How audit commands? | Compliance | store command, user, time, status | no logs | Privacy concerns?

### Deployment
50. How deploy frontend? | Practical | Vercel/Netlify static build | run dev server | Env vars?
51. How deploy backend? | Practical | Render/Railway/AWS with uvicorn/gunicorn | local only | Health check?
52. How Dockerize? | Infra | separate frontend build and backend image | Put secrets in image | Multi-stage?
53. CI/CD plan? | Engineering maturity | lint, test, build, deploy on main | manual upload | Rollback?
54. How manage secrets? | Security | cloud env vars/secret manager | commit `.env` | Rotation?

### Scaling
55. What changes at 1M users? | Scalability | CDN, load balancer, replicas, DB, Redis, queue | bigger server only | Bottleneck?
56. Why Redis? | Systems | cache, sessions/rate limit, ephemeral state | primary DB always | Eviction?
57. Why queue? | Async work | long tasks, retries, decoupling | every request synchronous | Which tasks?
58. How shard data? | DB scale | by user/conversation when needed | shard day one | Query impact?
59. How monitor? | Reliability | logs, metrics, traces, alerts | console.log only | Key metrics?

### Debugging
60. Gemini returns 429. | Incident handling | backoff, user message, quota check, caching | retry loop spam | UX?
61. News empty. | Debugging | check params, API key, provider response, fallback | blame frontend only | Logs?
62. Mic not working. | Browser issue | permission, support, HTTPS, event errors | backend issue | Fallback?
63. Website not opening. | Browser behavior | popup blocker or invalid URL | API failure always | User gesture?
64. Command times out. | Backend issue | inspect command, timeout, blocking app | increase timeout blindly | Background launch?

### Edge Cases
65. Empty input? | Validation | block unless image exists | send blank | UI indication?
66. Multiple tool calls? | Agent logic | execute each and append each tool result | ignore after first | Ordering?
67. Invalid tool args? | Robustness | try/catch JSON parse, validate schema | crash UI | Model retry?
68. Backend down? | Resilience | show friendly error and logs | blank screen | Health check?
69. Slow external APIs? | Resilience | timeouts, retries, cached fallback | wait forever | Timeout value?

### AI
70. Why tool calling? | AI understanding | lets model decide when external action is needed | hardcode keywords only | Hybrid approach?
71. What model is used? | Code familiarity | Gemini 2.0 Flash in app; test references 2.5 Flash | Say OpenAI GPT | Why Flash?
72. How manage context? | LLM basics | recent messages plus memory facts | send all forever | Summarization?
73. How evaluate answers? | Quality | test prompts, expected tool calls, manual QA | vibes only | Automated eval?
74. How handle hallucination? | Reliability | tools for real-time data, cite links, constrain prompt | trust model | Verification?

### Business/Product/Behavioral
75. What is the business value? | Product sense | improves productivity and demonstrates AI workflow automation | "cool UI" | Monetization?
76. What metric would you track? | Product thinking | task success rate, response latency, tool-call success | downloads only | Privacy?
77. Tell me a conflict/challenge. | Behavioral | use STAR story on command safety/rate limit | vague story | What did you learn?
78. What would you do differently? | Growth | backend proxy first, persisted memory, tests, command policy | nothing | Prioritization?
79. How explain to non-technical HR? | Communication | AI assistant that can talk, answer, fetch live data, and perform safe actions | technical jargon | User benefit?
80. Resume bullet to defend? | Verification | "Built full-stack AI assistant using React, FastAPI, Gemini, tool-calling, voice, and external APIs" | claiming millions of users | Evidence?

## 21. Cross Questions Cheat Sheet

JWT:
- Why not OAuth? OAuth is for delegated third-party login/access; JWT is a token format for my API sessions.
- What if JWT expires? Use refresh token flow.
- Can it be stolen? Yes, so use HTTPS, short expiry, HttpOnly cookies for refresh, and XSS prevention.

MongoDB:
- Why not MySQL? MySQL is great for relational data; chat/tool metadata is flexible and document-shaped.
- How handle transactions? Use MongoDB transactions where needed or PostgreSQL if relational consistency dominates.

Command execution:
- Why is it risky? Shell commands can modify files, leak secrets, or run malicious commands.
- How secure it? Allowlist, confirmation, sandboxing, audit logs, no arbitrary shell in production.

Gemini:
- Why not a local model? Local models improve privacy but need hardware and may have weaker multimodal/tool performance.
- How handle rate limits? Cache, backoff, quota monitoring, and user-facing retry messages.

## 22. Mock Interview

Use this interactively. Answer one question, then compare with the ideal answer.

1. Give me your 90-second project introduction.
2. Walk me through the complete architecture.
3. What exactly happens when the user asks for latest AI news?
4. How does Gemini know which tool to call?
5. Why did you choose React and FastAPI?
6. What is the most serious security issue?
7. How would you persist chat history and memory?
8. How would you deploy this to production?
9. How would you debug if the app works locally but fails after deployment?
10. What would you improve if you had two more weeks?

Evaluation rubric:
- Strong answer: specific, honest, mentions implementation and trade-offs.
- Weak answer: generic, overclaims features, ignores security.

## 23. Resume Verification

Good claims:
- "Built a React + FastAPI AI assistant integrating Gemini, tool-calling, voice input/output, news/weather APIs, and local system actions."
- "Implemented tool-call orchestration for weather, news, website opening, and command execution."
- "Designed a JARVIS-style dashboard with chat, memory panel, image upload, and diagnostic logs."

Avoid or qualify:
- Do not claim production-grade security yet.
- Do not claim real user authentication unless added.
- Do not claim persistent database storage unless implemented.
- Do not claim millions of users or cloud-scale deployment unless actually deployed.
- Do not claim fully safe command execution in current form.

Likely interviewer challenge:
- "You said secure local command execution. Show me the allowlist."
- Best response: "The current version has timeout handling and local-only execution, but I would not call it production secure. My production design would add strict allowlists, confirmations, sandboxing, and audit logs."

## 24. Real Interview Scenarios

Application crashes after deployment:
- Check browser console, network tab, environment variables, CORS, backend health, API base URLs, and build logs.
- Likely causes: missing env vars, wrong backend URL, CORS origin mismatch.

Database becomes slow:
- Current app has no DB. In production, check slow queries, indexes, query plans, connection pool, and data growth.
- Fix with indexes, pagination, caching, and query redesign.

Users report commands not executing:
- Check backend availability, CORS, request payload, command timeout, OS permissions, and server logs.
- Add clearer error messages and audit logs.

News numbers/results look wrong:
- Check provider response, query params, country mapping, fallback provider, caching, and publish dates.
- Normalize data and show source links.

Gemini gives an incorrect answer:
- Check prompt, context window, tool result content, model response, and whether real-time data was fetched.
- Add grounding, citations, and stricter tool use rules.

## 25. Company-Specific Questions

Magicpin:
- How would this assistant help local commerce merchants?
- How would you add location-aware recommendations?

Amazon:
- How would you scale the backend to millions of requests?
- How would you reduce latency and cost?

Google:
- How would you evaluate LLM tool-calling accuracy?
- How would you protect against prompt injection?

Microsoft:
- How would you integrate with Windows apps safely?
- How would enterprise authentication change the design?

Flipkart:
- How would you adapt this into a shopping assistant?
- How would you handle high-traffic sale events?

Swiggy/Zomato:
- How would you add restaurant search and order tracking?
- How would you design real-time notifications?

Uber:
- How would you design location and ETA integrations?
- How would you handle reliability during network failures?

## 26. One-Page Cheat Sheet

Project: JARVIS AI Assistant.

Core idea: A full-stack AI assistant that combines React UI, voice input/output, Gemini tool-calling, real-time data APIs, image input, and FastAPI-backed local actions.

Architecture: User -> React/Vite -> Gemini + FastAPI -> external APIs/local system -> final response.

Frontend: React state, chat UI, tabs, memory panel, vision upload, Web Speech Recognition, Speech Synthesis, tool-call loop.

Backend: FastAPI, Pydantic schemas, CORS, news endpoint, system command endpoint, optional Gemini proxy.

Main tools: `get_weather`, `get_news`, `open_website`, `execute_system_command`.

Be honest: No production auth or persistent DB yet. Memory is currently frontend state. Command execution must be secured before production.

Best technical talking point: I did not just call an AI API; I built an orchestration loop where the model can request tools, the app executes them, and the result is fed back for a final answer.

Biggest risk: command execution and exposed frontend API key.

Production fixes: backend-only LLM proxy, authentication, database, command allowlist, user confirmations, audit logs, rate limits, HTTPS, sanitized markdown, Redis caching.

Scaling plan: CDN for frontend, load-balanced FastAPI replicas, Redis cache, database with indexes, queues for long-running jobs, observability, Docker/Kubernetes.

Strong closing line: "This project taught me how to think beyond a normal CRUD app: how frontend UX, backend APIs, model reasoning, external tools, security, and scalability all come together in an AI product."
