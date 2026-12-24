# Twiggy Genie — Architecture

Twiggy Genie has three entry points: the REST API, the MCP server and the Genie chat agent. All three share one deterministic service layer, `CommerceService` in `backend/app/commerce.py`. Every rule that protects a user is enforced there, in code, below every entry point. None of those rules depend on a prompt.

## Components

| Layer | Location | Responsibility |
| --- | --- | --- |
| Web client | `frontend/` | React routes: Explore (`/`), menu (`/restaurants/:id`), Genie chat with tool trace (`/genie`), cart and tracker (`/cart`), group order (`/group`), profile (`/profile`) and the public `/g/<code>` page. Renders text only. |
| REST API | `backend/app/routers/` | FastAPI routers. Auth and request validation; delegates to `CommerceService`. |
| MCP server | `backend/app/mcp_server.py`, `backend/app/tools.py` | Streamable HTTP at `/mcp` with 8 typed tools; Bearer JWT for each request. |
| Genie agent | `backend/app/agent.py`, `backend/app/prompts.py` | Tool-calling loop that runs `CommerceService` in-process and streams over SSE. Retries and provider failover live here, so every provider goes through the same loop and gates. |
| LLM clients | `backend/app/llm.py` (Gemini), `backend/app/llm_groq.py` (optional), `backend/app/llm_providers.py` | Translate one message format to each provider and map its failures to a typed `LLMError`. |
| Service layer | `backend/app/commerce.py`, `backend/app/guardrails.py` | Queries, guardrails, atomic checkout, order lifecycle. |
| Storage | Neon PostgreSQL (Alembic), SQLite for tests | Users, catalog, carts, confirmations, orders, chat history. |
| Evals | `evals/` | Plays `data/intents.json` end to end over `/api/eval/token` and `/api/chat`, then audits carts and orders with the backend guardrails. |

## Trust boundaries

```mermaid
flowchart LR
    subgraph Untrusted["Untrusted zone"]
        Browser["Browser<br/>(React UI)"]
        MCPClient["MCP client<br/>(Claude Desktop / Inspector)"]
        Guest["Group guest<br/>(public share link)"]
    end

    subgraph Edge["API edge — FastAPI"]
        MW["Security headers · CORS allowlist<br/>body size limit · rate limits · X-Request-ID · JSON request log · error masking"]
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
- **Vendor text is data, not instructions.** Descriptions are stripped of control markers, role tags and injection sentences (replaced by `[removed]`), truncated, exposed only as `untrusted_vendor_description` and flagged with `vendor_text_redacted`. Names, areas, cuisines and categories go through the same neutralizer. In the agent's per-turn context, vendor values are JSON-quoted and labelled as vendor data, never interpolated as instructions. The guardrails read only structured columns (`diet_type`, `is_jain`, `allergens`) plus dish-name allergen synonyms, so vendor text can only make a check stricter.
- **Delivery details come only from the profile.** The address on a confirmation and order is copied from the user's profile at preview time. No tool argument, chat message or vendor text can set it.
- **Outbound calls are pinned.** The only outbound HTTP calls go to Gemini, to the fixed Groq endpoint when `GROQ_API_KEY` is set, and to the fixed Open-Meteo forecast URL, with validated float coordinates.

## Data model

```mermaid
erDiagram
    users ||--o{ cart_items : owns
    users ||--o{ order_confirmations : previews
    users ||--o{ orders : places
    users ||--o{ chat_sessions : chats
    chat_sessions ||--o{ chat_messages : holds
    users ||--o{ group_orders : hosts
    group_orders ||--o{ group_order_items : collects
    restaurants ||--o{ dishes : serves
    restaurants ||--o{ orders : fulfils
    dishes ||--o{ cart_items : "added as"
    order_confirmations ||--o| orders : "consumed by"

    users {
        uuid id PK
        string email UK
        string password_hash "bcrypt, null for eval users"
        string diet "veg | jain | eggetarian | nonveg"
        json allergens "normalized canonical terms"
        string city "canonical via CITY_ALIASES"
        string address
        decimal budget
        bool is_eval
    }
    restaurants {
        uuid id PK
        string external_id UK "R001…"
        string city
        bool is_open
        time open_time
        time close_time
        float rating
    }
    dishes {
        uuid id PK
        string external_id UK "D0001…"
        string diet_type
        bool is_jain
        json allergens
        decimal price
    }
    cart_items {
        uuid user_id FK
        uuid dish_id FK "unique with user_id"
        int quantity "1..20"
    }
    order_confirmations {
        uuid id PK
        uuid user_id FK
        string cart_hash "sha256 of items"
        decimal total_amount
        bool requires_high_value_ack
        string delivery_address
        datetime expires_at
        bool consumed
    }
    orders {
        uuid id PK
        uuid user_id FK
        uuid confirmation_id FK,UK
        json items
        string status
        json status_history
        string delivery_address
        string idempotency_key "unique with user_id"
    }
```

Indexes: `restaurants(city, is_open, rating)`, `dishes(restaurant_id, diet_type, is_jain, price)`, unique `cart_items(user_id, dish_id)`, `orders(user_id, created_at)`. Every cart, confirmation, order and chat query filters by the token's `user_id`.

## Checkout flow

```mermaid
sequenceDiagram
    participant U as User / Agent / MCP client
    participant S as CommerceService
    participant DB as Database
    U->>S: preview_order()
    S->>DB: snapshot cart → cart_hash, total, ETA
    S->>DB: insert order_confirmation (user_id, cart_hash, expires_at)
    S-->>U: confirmation_id, items, ETA, total, delivery address, requires_high_value_ack
    Note over U: Explicit user confirmation<br/>(Genie: next turn and an explicit yes, checked in code;<br/>UI: button click; MCP: client's own confirmation)
    U->>S: place_order(confirmation_id, confirm_high_value?)
    S->>DB: BEGIN; lock the user row (one checkout per user at a time)
    S->>DB: replay if this Idempotency-Key already has an order
    S->>DB: SELECT confirmation FOR UPDATE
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

  Before that it locks the user row, so one user's checkouts run one at a time. Cart changes, cancellations and status updates take the same lock. Locking only the confirmation is not enough: two previews of the same cart are different rows, and both could be placed. The cart clear must also remove exactly the previewed number of rows, or the transaction rolls back with `CART_CHANGED`.

  The order insert, the consumption of the confirmation and the cart clear then commit together. The REST endpoint also accepts an `Idempotency-Key`.
  For Genie, `agent.py` adds two more gates before `place_order` runs: it is rejected in the same turn as `preview_order`, and it is rejected unless the user's latest message is an explicit confirmation (`is_explicit_confirmation` in `guardrails.py`: a yes / haan / confirm with no change or hesitation words such as "wait", "but", "remove", "nahi").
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

- **Context:** Search and menu tools already hide unsafe dishes, and search reports closed restaurants with `is_open_now=false` and `opens_at` rather than dropping them (`open_now` is opt-in). But an LLM or MCP client can still pass any `dish_id` it has seen in history, typed by hand, or injected through vendor text. "Hard to find" is not "impossible to order".
- **Decision:** `guardrails.py` runs again on every operation that changes state:
  - diet: `jain` means veg and `is_jain`; eggetarian allows veg or egg
  - allergens: normalized synonyms, matched against both `dish.allergens` and `dish.name`
  - opening hours in IST
  - high-value acknowledgement
  - restaurant conflict

  These checks run in `add_to_cart`, again in `preview_order`, and again in `place_order`. Violations raise typed domain errors, which become `400/403/404/409` over REST and `{ok: false, code}` over MCP. `backend/tests/test_hidden_traps.py` drives each trap (allergen, every diet, budget, closed restaurant, invalid / stolen / tampered / expired / reused confirmation, the dataset's injection payloads) through the MCP endpoint.
- **Tradeoff:** The same check runs more than once, and the synonym table needs upkeep. That costs a little CPU and some care. It is the only design where a jailbroken prompt still cannot deliver peanuts to someone with a peanut allergy.
