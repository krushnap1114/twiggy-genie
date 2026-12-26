# Twiggy Genie

A food-commerce backend, authenticated MCP server, and natural-language ordering workspace built for India AI Open, Round 2 (AI Engineer). **All foods and delivery statuses are simulated. No payment is collected and no restaurant receives a real order.**

## Quick start (macOS, Linux, Windows)

Requirements: Python 3.12, Node 22 or later, Git. PostgreSQL 16 or a managed PostgreSQL URL for the deployed solution. SQLite is supported for development and tests. Gemini is optional locally, required for testing the actual LLM path.

From the extracted directory:

```bash
python3 -m venv .venv
source .venv/bin/activate                 # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cp .env.example .env                      # Windows: Copy-Item .env.example .env
cd frontend
npm ci
npm run build
cd ..
uvicorn backend.main:app --env-file .env --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Create an account, sign in, or choose the isolated demo account. No global shared cart. Swagger: http://127.0.0.1:8000/docs.

For frontend hot reload, run `npm run dev` in `frontend` in another terminal and open http://localhost:5173. Vite proxies API calls to port 8000.

### Set up PostgreSQL and Gemini

Edit the local `.env` file (never commit it):

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require
GEMINI_API_KEY=your_secret_key
GEMINI_MODEL=gemini-2.5-flash
MCP_INTERNAL_URL=http://127.0.0.1:8000/mcp
ENABLE_EVAL_TOKENS=true
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:8000,http://localhost:6274
```

Use the actual connection string from your managed PostgreSQL provider. Schema and original dataset are automatically initialized at startup. Without DATABASE_URL, the app uses a local SQLite file. Without a Gemini key, the UI explicitly identifies the deterministic fallback. The fallback is intentionally limited to common ordering phrases, never described as an LLM.

Alternatively, with Docker Desktop installed:

```bash
# optionally set GEMINI_API_KEY in .env first
docker compose up --build
```

Compose supplies local PostgreSQL and the complete application at port 8000.

## Demo flow

1. Sign up with city Pune, vegetarian, peanut allergy, budget 500.
2. Ask: "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian".
3. Watch the MCP tool traces and cart. Request "make it two" (budget may require clarification). Ask "swap for something less spicy" or "review order".
4. Say **yes** after a valid preview. Orders above ₹2,000 require a second yes.
5. Watch the simulated order status. Each status lasts 15 seconds, including PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED.
6. Use the Explore tab to discover dishes and change quantities. Use Profile to update the address, diet, allergens or budget. Changing profile clears the cart and invalidates previews.

## MCP contract (evaluation)

Remote endpoint: **`/mcp`** (Streamable HTTP, official Python SDK, authenticated bearer per request, no SSE legacy endpoint required).

Create a fresh isolated test user:

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
```

Response: `{"token":"..."}`. Eval tokens are intentionally available for the competition tests, expire in seven days, and only grant access to the new account. For remote testing replace the base URL with your public HTTPS URL.

Use **MCP Inspector**:

```bash
npx @modelcontextprotocol/inspector
```

Choose Streamable HTTP, enter `http://127.0.0.1:8000/mcp` or deployed HTTPS URL, add Authorization header `Bearer TOKEN`, connect, and list tools. If your Inspector version sends an Origin header, add its exact origin to ALLOWED_ORIGINS. The provided Python MCP smoke client is the reproducible verified client. For Cursor, the usual HTTP configuration is:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://YOUR-DEPLOYED-HOST/mcp",
      "headers": {"Authorization": "Bearer YOUR_TOKEN"}
    }
  }
}
```

Client UI/config syntax can vary by version. Never commit a token to Git. This service uses manually supplied bearer tokens, not full external OAuth discovery. Clients requiring OAuth-only authorization may need a compatible connector or an OAuth extension.

| Tool | Main input fields | Typed result |
|---|---|---|
| search_restaurants | city, cuisine, query, diet, veg, max_price, min_rating, max_eta, min_spice, max_spice, allergens, limit | restaurants with matching dishes |
| get_menu | restaurant_id | restaurant and safe dishes |
| add_to_cart | dish_id, quantity, replace, set_quantity, budget, max_eta, diet, allergens | complete cart |
| view_cart | none | complete cart |
| preview_order | none | cart, confirmation_id, expiry, extra-confirmation flag |
| place_order | confirmation_id, extra_confirmed | order |
| track_order | order_id | order |
| cancel_order | order_id | order |

Tools retain the supplied restaurant/dish IDs (R001, D0001, etc.). Quantity=0 removes; set_quantity=true changes absolute quantity; replace=true atomically replaces the cart. Supply a different budget only after explicit user authorization. Never treat the optional budget argument as permission to ignore a user budget. Tools reject invalid, expired, stale, replayed or cross-user confirmations. External MCP clients must display the preview and collect the user's approval; server cannot independently observe their private chat transcript.

## Testing

From project root:

```bash
python -m pytest tests/test_commerce.py -q
# In another terminal, with server running:
python tests/mcp_smoke.py
python tests/agent_smoke.py   # deterministic fallback smoke
python evaluations/run.py --limit 40 --output evaluations/results.json
```

Run the eval against deployment with `--url https://YOUR-DEPLOYED-HOST`. The script creates a fresh user per intent, sends the natural-language message to Genie, observes actual MCP trace and cart, ensures no order was placed before confirmation, then sends yes for preview cases and checks the order matches. The script compares the outcomes to the supplied expectations without providing those expectations to the agent. For a Gemini run set the actual model price rates in USD per million tokens in the evaluation process: INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION. If unavailable, cost is null rather than invented.

### Actual measured local results

| Metric | Measured |
|---|---:|
| Intents evaluated | 40 |
| Task successes | 35/40 |
| Task success rate | 87.5% |
| Observed constraint violations | 0 |
| Average MCP tool calls (including explicit yes turns) | 4.20 |
| Average end-to-end latency | 218.18 ms |
| Paid LLM cost | USD 0.00 (fallback) |
| Commerce unit tests | 6 passed |
| Real MCP SDK smoke | Passed |
| Multi-turn agent HTTP smoke | Passed |
| Production frontend build | Passed |

The reported 40-case run is **SQLite + no-key deterministic fallback**, not Gemini, not PostgreSQL and not a public deployment. Zero observed violations means only this specific test sample had zero detected violations, not a guarantee. The evaluation report includes individual checks and failure messages.

Known dataset mismatches: no open restaurant serving biryani in Pune; no exact restaurant named Spice House 7 in supplied catalogue; no open Desserts cuisine restaurants in Mumbai/Hyderabad. The agent refuses or offers a clearly labelled alternative instead of fabricating a dish or silently violating a constraint. These are counted as failures under the strict supplied expectations. User acceptance of an alternative generates a new preview, not an order.

## Deploy before submission

One-service deployment (Docker + managed PostgreSQL) avoids separate CORS/frontend issues.

1. Create a new **public** GitHub repository after the contest unlock date. From this directory run:
   ```bash
   git init
   git add .
   git commit -m "Build Twiggy Genie commerce and MCP"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/twiggy-genie.git
   git push -u origin main
   ```
2. Create a managed PostgreSQL database and a Gemini API key. Keep credentials in your host's secret environment variables.
3. Import the public GitHub repo into a Docker-capable host such as Render. The included Dockerfile builds the Vite frontend and serves it from FastAPI, including /mcp. The render.yaml example selects a paid always-on web service; confirm pricing and port before creating it. Set DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL and ENABLE_EVAL_TOKENS=true. For a single service set MCP_INTERNAL_URL to its loopback HTTP port; if using Render's default 10000, use http://127.0.0.1:10000/mcp. The application also uses PORT automatically when the URL is omitted.
4. Set ALLOWED_ORIGINS to your actual HTTPS frontend origin and any trusted testing client origins. Use TLS via your hosting provider. Never publish credentials.
5. Verify /api/health and root page, create account, run MCP client script with TWIGGY_URL set to deployed URL, and rerun all 40 evals using the configured Gemini model. Update README with separately measured Gemini results.
6. Verify all mandatory functionality from another browser/network, check uptime plan and database retention through Jan 31. Free hosting idle/sleep policies may fail the competition requirement. No hosting account was provisioned or public URL verified in this delivery.

### Suggested submission description (3 lines; adapt after verification)

Twiggy Genie is an authenticated AI food-ordering app using a FastAPI commerce backend and eight Streamable HTTP MCP tools.
Gemini/LangGraph interpret requests while server-side diet, allergen, ETA, budget and single-use confirmation checks protect the cart and orders.
The React workspace streams tool traces and chat, displays the live cart and simulates delivery tracking, with reproducible 40-intent evaluations.

## Important limitations and operational notes

- Allergy safety uses provided labels and a small conservative ingredient-name check; not a clinical guarantee, cross-contact and unknown ingredients are not represented by the dataset.
- The dataset has no delivery fees, taxation or payment details. Demo fee is ₹0. ETA uses prep time plus a distance-based travel estimate (Haversine, road multiplier 1.25, 22 km/h), not real routing. If no latitude/longitude is supplied, city centre is used; the non-geocoded address is stored and shown.
- Multiple restaurants can contribute to a cart; simulator uses one order lifecycle and max dish ETA. No real checkout or group ordering.
- Gemini is used for structured intent planning through LangGraph; Python executes MCP tools, then streams actual trace events and templated result text. It is not unbounded autonomous LLM tool execution or model-token streaming. The fallback supports basic Hinglish and exact confirmation words.
- Past-order preference memory is a small "usual" capability based on the last placed order in persisted conversation state, not a recommendation model. Voice uses browser speech APIs; availability and permission vary. Group ordering and weather integration not implemented.
- PostgreSQL code path uses row locks; SQLite uses BEGIN IMMEDIATE. The delivered tests exercised SQLite and real local HTTP transport, not a managed PostgreSQL instance. Run Compose tests before submission.
- Signup password hashes use scrypt; random bearer tokens are stored hashed, not raw. There is no email verification, refresh-token system, distributed rate limit or full OAuth server. For public high traffic add perimeter rate-limits to signup/token/chat endpoints and use secret management, logs, backups and HTTPS. Eval endpoint intentionally creates users to meet contract; disable outside competition when appropriate.
- A cart confirmation is bound to a snapshot and expires in five minutes. External MCP clients must actually ask the user before submitting the ID; the agent itself grants checkout only after an explicit yes. The server cannot prove consent in a third-party client's unseen UI.
- The project includes deployment configuration, but no external public GitHub repo or live URL was created. Verify and submit yourself; you are responsible for understanding the implementation under contest rules.

See ARCHITECTURE.md and WALKTHROUGH.md.
