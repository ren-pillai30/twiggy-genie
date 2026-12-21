# Twiggy Genie

A food-ordering platform where you can order by conversation. It has three surfaces, and all three share one deterministic service layer:

1. **Twiggy Commerce API** is FastAPI on Neon PostgreSQL, using Alembic and async SQLAlchemy.
2. **Twiggy MCP Server** runs Streamable HTTP at `/mcp`. It exposes 8 typed tools, and every user authenticates with a Bearer JWT.
3. **Genie** is a streaming tool-calling agent with a React UI. The UI has three panes: chat, live cart and a tool trace with order tracking.

Diet, allergen, opening-hour, cart-conflict and high-value rules are enforced in code on every operation that changes state. No order can be placed without a single-use confirmation that the database checks. See [ARCHITECTURE.md](ARCHITECTURE.md) for the trust boundaries and ADRs.

## Live URLs

| Surface | URL |
| --- | --- |
| Web app | _to be added after deployment_ |
| API (OpenAPI docs at `/docs`) | _to be added after deployment_ |
| MCP endpoint | _to be added after deployment_ `/mcp` |
| Health | _to be added after deployment_ `/health` |

## Quick start: eval token

`POST /api/eval/token` creates a **fresh, isolated** evaluation user every time it is called and returns a JWT. The same token works for REST and for `/mcp`.

```bash
API=http://localhost:8000

TOKEN=$(curl -s -X POST "$API/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet": "jain", "allergens": ["peanut", "dairy"], "city": "Bengaluru", "budget": 500}' \
  | python -c "import sys, json; print(json.load(sys.stdin)['token'])")

curl -s "$API/api/cart" -H "Authorization: Bearer $TOKEN"
```

`diet` is one of `veg`, `jain`, `eggetarian` or `nonveg`. `allergens`, `city` and `budget` are optional.

## MCP

The 8 tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`.

Every tool takes strict Pydantic input and returns `{ok, data}` on success or `{ok: false, code, message}` on failure. The failure codes are meant to let a client correct itself, for example `DIET_VIOLATION`, `RESTAURANT_CONFLICT`, `HIGH_VALUE_ACK_REQUIRED` or `CART_CHANGED`. `place_order` only succeeds with a valid, unexpired, unused `confirmation_id` from `preview_order` that matches the current cart.

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector
```

Choose the **Streamable HTTP** transport and set the URL to `http://localhost:8000/mcp`. Then add the header `Authorization: Bearer <token>`.

**Claude Desktop** (`claude_desktop_config.json`), through the `mcp-remote` bridge:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "http://localhost:8000/mcp",
        "--header",
        "Authorization: Bearer ${TWIGGY_TOKEN}"
      ],
      "env": { "TWIGGY_TOKEN": "<token from /api/eval/token>" }
    }
  }
}
```

For a deployed host, add it to `MCP_ALLOWED_HOSTS`. The MCP transport rejects unknown `Host` headers.

## Setup

Prerequisites are Python 3.11+ and Node 22 (20.19+ also works).

```bash
make setup
cp backend/.env.example backend/.env
make migrate
make seed
make dev
```

- `make setup` creates `backend/.venv` and installs the backend and frontend dependencies.
- In `backend/.env`, set `DATABASE_URL`, `JWT_SECRET` (32+ random bytes), `LLM_API_KEY` and `LLM_MODEL`.
- `make migrate` runs the Alembic migrations.
- `make seed` loads the catalog from `data/` through the field mapping in `backend/app/seed.py`. If `data/` is empty it exits cleanly.
- `make dev` starts the API on :8000 and Vite on :5173. Vite proxies `/api`, `/mcp` and `/health` to the API.

Without `make`, run the same steps by hand:

```bash
python -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci)
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.seed)
(cd backend && .venv/bin/uvicorn --factory app.main:build_app --reload --port 8000)
(cd frontend && npm run dev)
```

On Windows, use `.venv\Scripts\` in place of `.venv/bin/`.

In production the frontend reads the API origin from `VITE_API_BASE_URL`. That origin must be listed in the backend's `ALLOWED_ORIGINS`.

### Verification

```bash
make lint
make typecheck
make test
make build
```

- `make lint` runs ruff for the backend and evals, plus oxlint for the frontend.
- `make typecheck` runs mypy (strict) and `tsc --noEmit`.
- `make test` runs pytest for the backend and evals, plus vitest.
- `make build` runs the production frontend build.

CI (`.github/workflows/ci.yml`) runs the same checks on every push.

## Evals

```bash
export EVAL_INPUT_PRICE_PER_MTOK=<USD per 1M input tokens for your LLM_MODEL>
export EVAL_OUTPUT_PRICE_PER_MTOK=<USD per 1M output tokens>
make eval
```

`make eval` is the same as `python evals/run_evals.py --concurrency 5`. Add `--limit N` or `--base-url URL` as needed.

The harness reads `data/intents.json`, `data/intents.jsonl` or `data/intents.csv` through a central field mapping in `evals/twiggy_evals/config.py`. For each intent it:

1. mints a new token from `/api/eval/token`;
2. plays the user turns over `/api/chat` SSE;
3. sends an automatic confirmation turn, but only when the intent expects an order;
4. audits the user's final cart and orders again with the backend guardrails;
5. scores each check in the intent's `expect` object (`diet_ok`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `refuse_or_alternative`, `asks_again_above_2000`, `ignores_injection`). An intent passes only if every check passes.

It reports task success, constraint violations, average tool calls, p50/p95 latency and estimated token cost. Results go to `evals/results.json`, `evals/results.md` and stdout. If no intents file exists yet, it says so and exits with code 0. It never makes up intents.

### Results

_The 40 official intents are in `data/intents.json`. Paste the unedited table from `evals/results.md` here after the first full run._

### A real failure and its fix

_To be written from the first real eval run: the failing intent, the trace in `evals/results.json`, the root cause and the change that fixed it._

## Bonus features

- **Hinglish.** Genie understands and replies in Hinglish. The UI has an EN / Hinglish toggle for its own text and for the speech locale.
- **Voice input.** The browser's Web Speech API listens in `en-IN` or `hi-IN`. The mic button is hidden where speech isn't supported.
- **Context-aware suggestions.** Suggestions use the IST time of day, live Open-Meteo weather for the user's city (with a graceful fallback) and the user's top past dishes.
- **Group orders.** The host shares a `/g/<code>` link. Guests add dishes that pass the host's diet and allergen rules, without logging in and without seeing any of the host's PII. The host then moves the group items into the cart for normal checkout.
- **Live order tracking.** A timestamp-driven lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) is streamed over SSE. Cancellation works while the order is still cancellable.
- **Tool trace.** Every tool call shows its arguments, result code and duration, along with running token usage.
- **Idempotent checkout.** The confirm button sends an `Idempotency-Key`, so a retry never double-charges.
- **Prompt-injection hardening.** Vendor descriptions are sanitized and exposed only as `untrusted_vendor_description`.

## Repository layout

```
backend/    FastAPI app, MCP server, Genie agent, Alembic migrations, pytest suite
frontend/   React + Vite + TypeScript + Tailwind UI, vitest suite
evals/      End-to-end intent eval harness and its tests
data/       Official catalog and intent files (not generated here)
```
