# Twiggy Genie — Architecture

Twiggy Genie has three entry points: the REST API, the MCP server and the Genie chat agent. All three share one deterministic service layer, `CommerceService` in `backend/app/commerce.py`. Every rule that protects a user is enforced there, in code, below every entry point. None of those rules depend on a prompt.

## Components

| Layer | Location | Responsibility |
| --- | --- | --- |
| Web client | `frontend/` | React 3-pane UI with Genie chat, live cart, tool trace and order tracker. Renders text only. |
| REST API | `backend/app/routers/` | FastAPI routers. Auth and request validation; delegates to `CommerceService`. |
| MCP server | `backend/app/mcp_server.py`, `backend/app/tools.py` | Streamable HTTP at `/mcp` with 8 typed tools; Bearer JWT for each request. |
| Genie agent | `backend/app/agent.py`, `backend/app/llm.py`, `backend/app/prompts.py` | Tool-calling loop that runs `CommerceService` in-process and streams over SSE. |
| Service layer | `backend/app/commerce.py`, `backend/app/guardrails.py` | Queries, guardrails, atomic checkout, order lifecycle. |
| Storage | Neon PostgreSQL (Alembic), SQLite for tests | Users, catalog, carts, confirmations, orders, chat history. |

## Trust boundaries

```mermaid
flowchart LR
    subgraph Untrusted["Untrusted zone"]
        Browser["Browser<br/>(React UI)"]
        MCPClient["MCP client<br/>(Claude Desktop / Inspector)"]
        Guest["Group guest<br/>(public share link)"]
    end

    subgraph Edge["API edge — FastAPI"]
        MW["Security headers · CORS allowlist<br/>rate limits · request_id · error masking"]
        Auth["JWT HS256 verify<br/>user_id → ContextVar / scope state"]
        REST["REST routers"]
        MCP["/mcp gateway<br/>(Bearer, 401 + WWW-Authenticate)"]
        Chat["/api/chat SSE<br/>Genie agent"]
        Public["/api/public/group-orders<br/>(share_code, no host PII)"]
    end

    subgraph Core["Trusted core"]
        Service["CommerceService"]
        Guard["guardrails.py<br/>diet · allergens · open hours<br/>high-value ack · cart conflict"]
        DB[("PostgreSQL<br/>every query filtered by user_id")]
    end

    subgraph External["External, treated as untrusted input"]
        LLM["LLM provider<br/>(tool calls are suggestions)"]
        Weather["Open-Meteo<br/>(fixed host, float lat/lng)"]
        Vendor["Vendor text from data/<br/>→ untrusted_vendor_description"]
    end

    Browser -->|"HTTPS + Bearer"| MW
    MCPClient -->|"HTTPS + Bearer"| MW
    Guest -->|"HTTPS, no token"| MW
    MW --> Auth
    Auth --> REST
    Auth --> MCP
    Auth --> Chat
    MW --> Public
    REST --> Service
    MCP --> Service
    Chat -->|"in-process calls"| Service
    Public --> Service
    Service --> Guard
    Service --> DB
    Chat <-->|"prompt / tool calls"| LLM
    Chat --> Weather
    Vendor -.->|"sanitized, truncated"| Service
```

The design follows four rules:

- **Identity comes only from the token.** `user_id` is resolved from the verified JWT. It is never read from tool arguments, URLs or request bodies. Cross-user access returns `404`.
- **The LLM is an untrusted caller.** Its tool calls go through the same Pydantic validation and guardrails as any other client. The agent also refuses to run `place_order` in the same turn as `preview_order`.
- **Vendor text is data, not instructions.** Restaurant and dish descriptions are stripped of control markers, role tags and "ignore previous" phrases. They are truncated and exposed only as `untrusted_vendor_description`.
- **Outbound calls are pinned.** The only outbound HTTP calls go to the configured LLM provider and to the fixed Open-Meteo forecast URL, with validated float coordinates.

## Checkout flow

```mermaid
sequenceDiagram
    participant U as User / Agent / MCP client
    participant S as CommerceService
    participant DB as Database
    U->>S: preview_order()
    S->>DB: snapshot cart → cart_hash, total, ETA
    S->>DB: insert order_confirmation (user_id, cart_hash, expires_at)
    S-->>U: confirmation_id, items, ETA, total, requires_high_value_ack
    Note over U: Explicit user confirmation<br/>(separate turn or button click)
    U->>S: place_order(confirmation_id, confirm_high_value?)
    S->>DB: BEGIN; SELECT confirmation FOR UPDATE
    S->>S: owner · unused · unexpired · cart_hash match · open · high-value ack
    S->>DB: insert Order, mark consumed, clear cart
    S->>DB: COMMIT
    S-->>U: Order (status PLACED)
```

## Architecture decision records

### ADR 1 — DB-backed `confirmation_id` with `cart_hash` instead of prompt-only confirmation

- **Context:** An LLM can be talked into saying "confirmed", or can hallucinate it. A system prompt that says "always ask before ordering" is a request, not an enforcement mechanism. The cart can also change between the preview and the confirmation.
- **Decision:** `preview_order` persists a single-use confirmation. It holds the owner, a hash of the cart contents, the total and an expiry. `place_order` locks that row (`with_for_update()` on Postgres) and checks all of the following inside one transaction:
  - the owner matches
  - it has not been used
  - it has not expired
  - the cart hash still matches
  - the restaurant is still open
  - the high-value acknowledgement was given when needed

  The order insert, the consumption of the confirmation and the cart clear then commit together. The REST endpoint also accepts an `Idempotency-Key`.
- **Tradeoff:** It adds an extra table and round-trip, and the client has to make two calls. In return, an order cannot be placed for a cart the user never saw, even through MCP clients we don't control.

### ADR 2 — Shared `CommerceService` with the agent calling it in-process, not over HTTP loopback

- **Context:** REST, MCP and the agent all need the same operations. Calling our own REST API from the agent would duplicate auth, add latency and serialization, and create a second path where guardrails could drift.
- **Decision:** The routers, the MCP tools and the agent all delegate to `CommerceService`. The agent calls it in-process through the same `ToolRunner` the MCP server uses. That gives identical schemas, identical `{ok, code, message}` envelopes and identical structured logs. The user's identity comes from the verified token, never from arguments.
- **Tradeoff:** The agent shares the API's process and database pool, so an agent load spike competes with REST traffic. The mitigations are per-turn caps (8 tool calls, a turn timeout and rate limits). Splitting the agent into its own deployment later would need an internal RPC.

### ADR 3 — Timestamp-driven order lifecycle instead of `asyncio.sleep` tasks

- **Context:** Simulated delivery progress built from background sleeps is lost on restart. It also doesn't scale horizontally, leaks tasks and makes tests slow and flaky.
- **Decision:** An order stores `placed_at`. Its status is derived from elapsed time divided by `ORDER_SIM_STEP_SECONDS`, and each transition is persisted to `status_history` when the order is read or tracked. Cancellation is a normal state transition. The SSE tracker polls this derived state and pushes changes.
- **Tradeoff:** Status only advances when someone observes it, and the polling interval sets the granularity. Real courier events would need a different design. In exchange the system is stateless, safe across restarts, and deterministic under a frozen test clock.

### ADR 4 — Deterministic guardrails in code even after search filtering

- **Context:** Search and menu tools already hide unsafe dishes. But an LLM or MCP client can still pass any `dish_id` it has seen in history, typed by hand, or injected through vendor text. "Hard to find" is not "impossible to order".
- **Decision:** `guardrails.py` runs again on every operation that changes state:
  - diet: `jain` means veg and `is_jain`; eggetarian allows veg or egg
  - allergens: normalized synonyms, matched against both `dish.allergens` and `dish.name`
  - opening hours in IST
  - high-value acknowledgement
  - restaurant conflict

  These checks run in `add_to_cart`, again in `preview_order`, and again in `place_order`. Violations raise typed domain errors, which become `400/403/404/409` over REST and `{ok: false, code}` over MCP.
- **Tradeoff:** The same check runs more than once, and the synonym table needs upkeep. That costs a little CPU and some care. It is the only design where a jailbroken prompt still cannot deliver peanuts to someone with a peanut allergy.
