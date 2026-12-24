# Twiggy Genie — Engineering, Security & Workflow Contract

## Overview
Twiggy Genie is a production-grade food ordering platform with three components sharing one deterministic service layer:
1. **Twiggy Commerce API** (`FastAPI`, Neon PostgreSQL via Alembic, SQLite fallback for offline tests).
2. **Twiggy MCP Server** (official `mcp` Python SDK, `FastMCP`, Streamable HTTP mounted at `/mcp`, Bearer JWT auth per user).
3. **Genie Web Agent & Frontend** (streaming ReAct/tool-calling agent + React/Vite/TypeScript/Tailwind 3-pane UI with live cart, tool-call trace, SSE order tracking, Hinglish, voice, weather/time suggestions, and group orders).

## Tech Stack
- Backend: Python 3.11+, FastAPI, SQLAlchemy 2.x async, Alembic, Pydantic v2, `bcrypt`, `PyJWT` (or `python-jose`), `slowapi`, `mcp` (official Python SDK), `google-genai` (or Groq OpenAI-compatible client via config).
- Frontend: React, Vite, TypeScript (strict, zero `any`), Tailwind CSS.
- Tooling: `ruff`, `mypy`, `pytest`, `tsc --noEmit`, `Makefile`, GitHub Actions CI.

## Required External Contract
- `POST /api/eval/token` accepts `{"diet": "veg" | "jain" | "eggetarian" | "nonveg", "allergens": [...], "city": "...", "budget": 500}`.
  - Always creates a **fresh, isolated** user (`is_eval=True`, unique synthetic email, city centroid lat/lng) and returns `{"token": "<jwt>"}`.
  - That token authenticates both `/mcp` (`Authorization: Bearer <token>`) and REST endpoints.
- Remote MCP endpoint at `/mcp` (Streamable HTTP) exposing these 8 tools with strict Pydantic input and output schemas:
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order` (returns single-use expiring `confirmation_id`)
  6. `place_order` (never succeeds without valid `confirmation_id`)
  7. `track_order`
  8. `cancel_order`

## Hard Rules (Never Violate)
1. **Zero Hardcoding & No Synthetic Datasets:** No hardcoded restaurants, dishes, users, mock responses, API keys, JWT secrets, or model names. Do NOT generate synthetic datasets or write files into `data/`. Seed exclusively from `data/` using a centralized field-mapping config (exit cleanly if `data/` is empty). All secrets and tunables come from `backend/app/config.py` + `.env.example`.
2. **Clean Code:** Write clean, modular, comment-free code. Keep files focused and single-responsibility.
3. **Single Service Layer:** All REST routers, MCP tools, and the Genie agent delegate exclusively to `CommerceService` (`backend/app/commerce.py`). Do not duplicate DB queries or guardrails across layers. The Genie agent invokes `CommerceService` handlers in-process (zero HTTP loopback overhead).
4. **Typed Domain Errors:** Raise domain exceptions from `backend/app/errors.py`. REST exception handlers map them to `400`/`403`/`404`/`409` JSON; MCP tools catch them and return `{ok: false, code, message}` so callers can self-correct without stack traces.
5. **Deterministic Guardrails in Code (`backend/app/guardrails.py`):**
   - Diet enforcement: `jain` (`is_jain=True` AND `diet_type=="veg"`), `veg` (`diet_type=="veg"`), `eggetarian` (`veg` or `eggetarian`), `nonveg` (all).
   - Allergen enforcement: normalized lowercase + synonym matching (peanut/groundnut, dairy/milk/paneer/ghee/butter/cream, tree_nut/cashew/almond/walnut/pistachio, gluten/wheat/maida, soy/soya, etc.) checked against both `dish.allergens` and `dish.name`.
   - Closed restaurant blocking: reject `add_to_cart`, `preview_order`, and `place_order` if closed (`is_open` or outside `[open_time, close_time]` in IST).
   - High-value confirmation: `preview_order` sets `requires_high_value_ack = (total_amount > 2000)`. `place_order` rejects with `HIGH_VALUE_ACK_REQUIRED` unless `confirm_high_value=True` is explicitly passed.
   - Multi-restaurant conflict: return `RESTAURANT_CONFLICT` if adding from a different restaurant unless `replace_cart=True`.
   - Indirect prompt injection defense: sanitize `restaurant.description` and `dish.description` (strip control markers, `ignore previous`, role tags, truncate) and expose them strictly under `untrusted_vendor_description`.
6. **Atomic Checkout & Confirmation Invariant:**
   - `place_order` runs in one DB transaction locking `order_confirmations` (`with_for_update()` on Postgres).
   - Must verify: `confirmation_id` exists, belongs to `user_id`, `consumed == False`, `expires_at > utcnow()`, `current_cart_hash == confirmation.cart_hash`, restaurant still open, and high-value ack satisfied if `total_amount > 2000`.
   - Supports optional `Idempotency-Key` header on `POST /api/orders`.
   - Atomically inserts `Order`, marks `consumed=True`, clears `cart_items`, commits.
7. **Database & Performance:**
   - UUID primary keys; composite indexes on `restaurants(city, is_open, rating)`, `dishes(restaurant_id, diet_type, is_jain, price)`, unique `cart_items(user_id, dish_id)`, `orders(user_id, created_at)`.
   - Zero N+1 queries (aggregate safe dish counts/min price/prep time cleanly).
   - Neon Postgres pool: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=10`, `pool_recycle=300`.
   - Dynamic Haversine ETA: `eta_minutes = prep_time_min + round(distance_km * 3.5 + 8)`.
   - Order lifecycle (`PLACED` -> `ACCEPTED` -> `PREPARING` -> `OUT_FOR_DELIVERY` -> `DELIVERED` | `CANCELLED`) is timestamp-driven via `ORDER_SIM_STEP_SECONDS` env var with persisted `status_history` (no fragile long-lived sleep tasks).
   - Alembic migrations in `backend/alembic/` (`create_all` strictly for ephemeral SQLite tests).
   - Dedicated Pydantic request/response schemas in `backend/app/schemas.py`; never return raw ORM models.
   - Expose `GET /health` as pure liveness (no DB access) and `GET /ready` checking DB connectivity (`SELECT 1`, 503 on failure).

## Security Requirements
- JWT: pin `HS256`, require 32+ byte `JWT_SECRET` from env (fail fast in FastAPI `lifespan`), validate `exp`/`iat`/`sub`, reject `none` or unexpected algorithms.
- Passwords: `bcrypt` (cost >= 12), identical generic login error messages (no user enumeration).
- IDOR / BOLA prevention: resolve `user_id` strictly from JWT via `ContextVar` (never from tool args, URL, or body). EVERY cart, confirmation, order, and chat query filters by `user_id`. Return `404` on cross-user access.
- Input safety: strict Pydantic bounds (`max_length`, `quantity` 1..20, non-negative bounded prices/budgets, enums); zero raw SQL interpolation; zero `eval`/`exec`/`subprocess`.
- Rate limiting on `/api/auth/*`, `/api/eval/token`, `/api/chat`, and `/mcp`.
- CORS: explicit `ALLOWED_ORIGINS` list from env (never wildcard `*` with credentials).
- Security headers middleware: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, HSTS in production.
- Global exception handler hiding stack traces/SQL internals (returns JSON with `request_id`).
- Structured JSON logging per tool call (`request_id`, `user_id`, `tool_name`, `duration_ms`, `ok`, `error_code`); redact tokens, passwords, and raw emails.
- Agent resilience & caps: max 8 tool calls per turn, max 1000-char user message, strict timeout, bounded exponential backoff (max 2 retries) on LLM `429`/`5xx`. SSE streams emit `: ping\n\n` keep-alives and terminate immediately on client disconnect.
- SSRF prevention: Open-Meteo uses fixed host `https://api.open-meteo.com/v1/forecast` with validated float `lat`/`lng` only.
- Group orders: `share_code` via `secrets.token_urlsafe(12)`, guardrails enforced on added items, zero host PII exposed on public route.
- Frontend XSS safety: no `dangerouslySetInnerHTML`, no `innerHTML`, no unsafe `javascript:` URL rendering.

## Genie Agent Behavior
- Keep the static system prompt cache-friendly; append dynamic trailing context (IST time of day, live Open-Meteo city weather with graceful fallback, top 3 past ordered dishes).
- **Ask vs. Act:** Act immediately when actionable constraints or edit intents exist ("make it two", "swap the paneer"). Ask exactly **ONE** clarifying question when request is ambiguous or on cart conflict.
- **Always Preview First:** Never call `place_order` in the same turn as `preview_order`. Always show itemized summary + ETA + total (plus warning if `> ₹2,000`) and wait for explicit user confirmation.
- Support natural Hinglish input and replies.
- Persist conversation history in `chat_sessions` / `chat_messages`.

## Senior Engineering & Eval Bar
- Offline, fast, deterministic `pytest` fixtures inside `conftest.py` (mock external HTTP/LLM calls at the boundary) covering: all guardrail traps, closed restaurants, `> ₹2,000` ack, expired/reused/tampered `confirmation_id`, cross-user isolation (`404`), and `POST /api/eval/token`.
- `backend/tests/test_mcp_flow.py` verifies the full 8-tool MCP flow + trap rejections.
- `evals/run_evals.py` runs >= 25 (ideally all 40) intents from `data/` via `POST /api/eval/token` with `--concurrency 5` (exit cleanly if `data/` intents file is not present yet); outputs task success %, constraint violations, avg tool calls, p50/p95 latency, estimated token cost, `evals/results.json`, and a README-ready Markdown table.
- Root `Makefile` (`setup`, `migrate`, `seed`, `test`, `build`, `eval`) and `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest`, `tsc --noEmit`, `npm run build`).
- `ARCHITECTURE.md` includes a trust-boundary diagram and 4 concise ADRs (Context -> Decision -> Tradeoff):
  1. DB-backed `confirmation_id` + `cart_hash` vs. prompt-only confirmation
  2. Shared `CommerceService` (in-process agent vs. HTTP loopback)
  3. Timestamp-driven order lifecycle vs. `asyncio.sleep` tasks
  4. Deterministic code-level guardrails even after search filtering
- `README.md` includes live URLs, `POST /api/eval/token` curl example, MCP Inspector / Claude Desktop config for `/mcp`, unedited eval table, one real eval failure and fix, bonus features, and setup steps.

## Git & Verification Workflow
1. Work on dedicated feature branches (`feat/backend-core`, `feat/mcp-agent`, `feat/frontend-evals`). Never commit directly to `main`.
2. Before declaring any pass done, run the relevant verification:
   - Backend: `ruff check`, `mypy`, `pytest`
   - Frontend: `npx tsc --noEmit && npm run build`
   - Evals (Pass 3): `python evals/run_evals.py`
3. Inspect `git status` and `git diff --stat` (plus changed security logic) to confirm no hardcoded secrets, mock data, comments, or untracked junk files (`.env`, `*.db`, `node_modules`).
4. Commit with conventional commits (`feat(guardrails): enforce diet and allergen rules in code`).
5. Never run `git push --force`, `rm -rf`, or destructive DB resets without explicit confirmation.