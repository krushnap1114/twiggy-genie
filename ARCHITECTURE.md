# Architecture

```mermaid
flowchart TD
  U[React browser: chat, cart, profile] -->|Bearer REST / SSE| A[FastAPI]
  E[External MCP client] -->|Bearer Streamable HTTP| M[Official FastMCP /mcp]
  A --> G[LangGraph structured planner]
  G --> L[Gemini structured output]
  G --> O[Deterministic agent orchestration]
  O -->|Actual MCP ClientSession| M
  M --> S[Commerce services and guardrails]
  A --> S
  S --> D[(PostgreSQL or development SQLite)]
  D --> S
  S --> M
  M --> O
  O -->|Tool / cart / order / delta events| A
  A --> U
```

## Modules and trust boundaries

- `backend/main.py`: REST routes, lifecycle, static production UI and SSE streams; resolves authenticated user from bearer.
- `backend/db.py`: SQL DB-API repository with parameterized queries and dialect-neutral DDL. Loads original dataset records once, preserving IDs. PostgreSQL uses psycopg; SQLite for fast local testing.
- `backend/auth.py`: salted scrypt password hashes, 256-bit opaque random bearer tokens hashed with SHA-256 in DB, expiry and identity resolution.
- `backend/models.py`: Pydantic profile, filters, tool payloads and outputs. Canonical allergen labels and allowed cities/diet enums.
- `backend/commerce.py`: search, menu, cart and orders; only source of truth for safety. Cart mutations and placement lock the user row in PostgreSQL or use a SQLite write transaction.
- `backend/mcp_server.py`: official FastMCP eight tools with typed return models, stateless Streamable HTTP. ASGI bearer middleware sets a request-local ContextVar; no trust in user IDs from the model. Reject disallowed Origin headers. Remote TLS/host validation delegated to hosting reverse proxy.
- `backend/agent.py`: LangGraph planning node (Gemini structured function output or clearly identified local parser), real MCP ClientSession, deterministic orchestration, persisted context and server-confirmed preview. The model proposes an intent; Python selects tools, validates outputs and stages actions. A model does not have permission to directly call place_order in a first turn.
- `frontend/src/main.tsx`: React + TypeScript, account/profile, chat and trace, restaurant list, live cart and order history; fetch-based authenticated SSE; speech recognition/synthesis if available.
- `evaluations/run.py`: full intent suite through HTTP, records per-case results.
- `tests/`: deterministic business-rule tests and remote MCP smoke.

## Relational data model

```mermaid
erDiagram
  USERS ||--o{ TOKENS : owns
  USERS ||--|| CARTS : owns
  USERS ||--o{ CONFIRMATIONS : owns
  USERS ||--o{ ORDERS : owns
  USERS ||--|| CONVERSATIONS : owns
  RESTAURANTS ||--o{ DISHES : provides
```

Users: id, unique email, password hash, profile JSON. Tokens: digest, user FK, expires. Restaurants and dishes: original ID and original JSON record, dish FK to restaurant. Carts: user PK, version, JSON items (dish ID -> quantity) and constraints. Confirmation: opaque ID, user FK, version, snapshot SHA-256, expiry, consumed, high-value flag. Orders: immutable purchase snapshot, owner, creation time and cancellation flag. Conversations: owner, last request, pending preview, proposed alternative, last order and second-confirmation state.

JSON snapshots simplify this fixed dataset and prevent historical prices from changing. Foreign keys bind user-owned objects; all read/write lookups use authenticated identity. For larger production systems normalize cart and order line items and add migration tooling and catalogue indexes.

## Search and safe ordering

1. Retrieve user's profile from DB, filter open restaurants by user city, cuisine and rating; filter dishes by diet, allergens, price, spice, query, rating and ETA.
2. ETA = prep minutes + max(3, ceil(great-circle km × 1.25 / 22 × 60)). User coordinates if provided; city centre otherwise.
3. Agent uses budget per basket (price × quantity) rather than checking only unit price. For direct tools, add_to_cart rechecks total.
4. Every cart update validates *every* remaining item, both persistent restrictions and request-specific exclusions; no cart mutation survives rejection.
5. Preview recomputes cart; rejects empty or overspent cart; returns expiring (300 s) nonce and locks it to user ID, exact snapshot, cart version, amount and current profile/address context.
6. Agent waits for a separate explicit yes. For >₹2,000, first yes produces a second confirmation request, second yes passes extra_confirmed flag.
7. Checkout transaction checks ownership, expiry, consumption, cart version, snapshot hash, safety, budget and high-value flag again; inserts order, consumes nonce, clears cart atomically.
8. Profile changes clear cart, invalidate pending confirmations and conversation. Order state changes based on server elapsed time. Only eligible owned orders can be cancelled.

## Security rationale

Prompt injections are data, not commands. The original description is kept in the seeded DB, never exported to agent-facing restaurant models. Gemini receives only user request and scoped context; tool parameters are validated and privileged actions remain deterministic. Authentication identity is derived from bearer digest lookup. SQL parameters are bound, not concatenated. Tokens and credentials must not be logged or committed.

External assistants see the same contract as Genie. The server can enforce the nonce and high-value flag, not independently prove that a remote assistant collected human consent; consent collection is a client responsibility explicitly documented in tool descriptions.

## Environment and deployment

Docker multi-stage build: compile the frontend in Node, copy dist into Python backend image. FastAPI serves API, frontend and MCP at same public origin. Dedicated PostgreSQL database persists profiles/carts/orders across restarts. Local fallback uses SQLite. Server status computed from persisted created_at, so process restart does not reset delivery simulation. Authenticated order-event SSE periodically checks the order status and sends only changes.

## Production behaviour and trade-offs

The Singapore Render service exposes the UI and API at the same origin. The agent connects to the local HTTP MCP endpoint inside the container with the caller’s bearer token. Public MCP clients use HTTPS. A successful health check alone only confirms the web process is responding. The smoke client exercises authentication and actual tool calls.

At startup, the repository compares catalogue IDs and inserts missing records in batches of up to 250. Existing records are preserved. This repairs missing IDs but does not refresh existing rows when a dataset changes. PostgreSQL uses a process-local pool of one to four connections with a checkout check. The FastAPI lifespan opens and closes it. DB_POOL=0 restores per-transaction connections. SQLite retains its separate path. Writes acquire a user row lock and complete inside a transaction. The pool shares connections, while every query for private state must still use the authenticated owner.

Each MCP HTTP request authenticates the caller. A single order can therefore involve many database round trips. Synchronous database work can also delay concurrent requests. The production timing sample in README covers whole evaluation cases, including client overhead. It cannot identify individual query costs. A useful next measurement is time spent acquiring connections, running SQL and awaiting model responses, with tokens and customer data excluded from logs.
