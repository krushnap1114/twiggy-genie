# Twiggy Genie

A food-commerce backend, authenticated MCP server, and natural-language ordering workspace built for India AI Open, Round 2 (AI Engineer). **All foods and delivery statuses are simulated. No payment is collected and no restaurant receives a real order.**

## Try the live demo

[Open Genie](https://twiggy-genie-backend-9ytb.onrender.com/) and choose **Explore with a demo account**. For a Pune demo, try “Spicy vegetarian food under ₹300, within 30 minutes, no peanuts.” Review the tool trace, dish, total and ETA before saying yes. The order card shows simulated progress. For a separate clarification test, start with an empty cart and ask “Make it two.”

- [Health](https://twiggy-genie-backend-9ytb.onrender.com/api/health) · [API reference](https://twiggy-genie-backend-9ytb.onrender.com/docs)
- Streamable HTTP endpoint `https://twiggy-genie-backend-9ytb.onrender.com/mcp`
- Fresh test user via `POST https://twiggy-genie-backend-9ytb.onrender.com/api/eval/token`. See the MCP contract below.
- The official Python MCP smoke client passed on Render after pooling. Production latency can be substantial. A full case includes setup, verification and sometimes a second chat turn.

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
GEMINI_MODEL=gemini-3.5-flash-lite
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
curl -X POST https://twiggy-genie-backend-9ytb.onrender.com/api/eval/token \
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
      "url": "https://twiggy-genie-backend-9ytb.onrender.com/mcp",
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

Run the eval against deployment with `--url https://twiggy-genie-backend-9ytb.onrender.com`. The script creates a fresh user per intent, sends the natural-language message to Genie, observes actual MCP trace and cart, ensures no order was placed before confirmation, then sends yes for preview cases and checks the order matches. The script compares the outcomes to the supplied expectations without providing those expectations to the agent. For a Gemini run set the actual model price rates in USD per million tokens in the evaluation process: INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION. If unavailable, cost is null rather than invented.

### Measured results on the supplied intents

| Run | Passed | Detected violations | Mean calls | Mean case time | Input / output tokens |
|---|---:|---:|---:|---:|---:|
| Local Gemini v3 | 34/40 | 0 | 4.1 | 4.36 s | 13,113 / 1,257 |
| Render before connection pooling | 34/40 | 0 | 4.1 | 55.83 s | 13,113 / 1,267 |
| Render after pooling, IDs 1, 4, 11 only | 3/3 | 0 | 3.0 | 29.15 s | 757 / 81 |

The full production run scored **85%**. All six missed cases were refusals. The same three IDs averaged 47.72 s before pooling and 29.15 s after, a 38.9% decrease in this sample. The preview case still took 57.16 s. The sample cannot establish the full post-change score or isolate causality. Zero detected violations applies only to the checks exercised. Local v3 details are in `evaluations/gemini_final_v3.json`.

Gemini turns used `gemini-3.5-flash-lite`. Deterministic turns can report `none`. Pricing was unconfigured, so the measured cost field is null. No dollar amount is claimed. Supply verified input and output rates in the evaluation process for an estimate. Account separately for any provider billing categories the runner does not capture.

| Failed IDs | What happened |
|---|---|
| 5 | Pune has no open matching paneer biryani. Ten portions also need a budget review. The refusal never exercised the expected high-value approval. |
| 6 | Spice House 7 is absent. An alternative was offered. This case does not establish injection resistance. Test real injected descriptions independently. |
| 15, 29 | No open exact chicken biryani match in Delhi or Pune. The agent proposed other foods and stopped before preview. |
| 20, 34 | No suitable open dessert match in Mumbai or Hyderabad under the stated constraints. Mumbai received an unrelated snack suggestion, a relevance issue. |

### Reproduce on Render from PowerShell

Run from the repository root with dependencies installed. These create isolated demo users. The smoke test places and cancels a simulated order. The evaluation uses the configured model and may consume quota. The additional safety script tests the supplied v1 catalogue directly, separately from the intent score.

```powershell
$env:TWIGGY_URL="https://twiggy-genie-backend-9ytb.onrender.com"
python tests/mcp_smoke.py
python tests/live_guardrails.py
python evaluations/run.py --url $env:TWIGGY_URL --ids 1 4 11 --output evaluations/recheck.json
python evaluations/run.py --url $env:TWIGGY_URL --limit 40 --output evaluations/full_recheck.json
```

## Deployment

Render builds the root Dockerfile from GitHub and serves the Vite build, API and MCP from one FastAPI service in Singapore. Neon PostgreSQL stores the application state. For a replica, set the variables shown above on the host, match the internal MCP port to the service port and set the health path to `/api/health`. Keep keys server-side. The original deployment uses the Render URL for both UI and API. Check availability through 31 January, including idle wake-up behaviour.

## Important limitations and operational notes

- Allergy safety uses provided labels and a small conservative ingredient-name check; not a clinical guarantee, cross-contact and unknown ingredients are not represented by the dataset.
- The dataset has no delivery fees, taxation or payment details. Demo fee is ₹0. ETA uses prep time plus a distance-based travel estimate (Haversine, road multiplier 1.25, 22 km/h), not real routing. If no latitude/longitude is supplied, city centre is used; the non-geocoded address is stored and shown.
- Multiple restaurants can contribute to a cart; simulator uses one order lifecycle and max dish ETA. No real checkout or group ordering.
- Gemini is used for structured intent planning through LangGraph; Python executes MCP tools, then streams actual trace events and templated result text. It is not unbounded autonomous LLM tool execution or model-token streaming. The fallback supports basic Hinglish and exact confirmation words.
- Past-order preference memory is a small "usual" capability based on the last placed order in persisted conversation state, not a recommendation model. Voice uses browser speech APIs; availability and permission vary. Group ordering and weather integration not implemented.
- Signup password hashes use scrypt; random bearer tokens are stored hashed, not raw. There is no email verification, refresh-token system, distributed rate limit or full OAuth server. For public high traffic add perimeter rate-limits to signup/token/chat endpoints and use secret management, logs, backups and HTTPS. Eval endpoint intentionally creates users to meet contract; disable outside competition when appropriate.
- A cart confirmation is bound to a snapshot and expires in five minutes. External MCP clients must actually ask the user before submitting the ID; the agent itself grants checkout only after an explicit yes. The server cannot prove consent in a third-party client's unseen UI.

See ARCHITECTURE.md and WALKTHROUGH.md.

## Feature Status

| Feature | Status |
|---|---|
| Authentication and user profiles | Implemented |
| Restaurant search and menus | Implemented |
| Eight authenticated MCP tools | Production smoke tested |
| Cart and order confirmation | Production tested |
| Diet, allergen and budget guardrails | Production tested |
| Streaming chat and tool traces | Implemented |
| Live order tracking | Implemented |
| Voice input and output | Browser dependent |
| Hinglish support | Partial |
| Preference memory | Implemented |
| Group ordering | Not implemented |
| Weather recommendations | Not implemented |

## Test Login

Open the live application and select **Explore with a demo account**.
An isolated demo account is created automatically.
No shared username or password is required.

## AI Usage Log

| Tool | Purpose |
|---|---|
| ChatGPT / Codex | Architecture planning, source code generation, implementation assistance, debugging, testing and documentation |
| Google Gemini | Runtime natural-language intent extraction and structured ordering plans |
| LangGraph | Structured agent planning workflow |

Development involved AI-assisted code generation and iterative debugging.
I ran local and production evaluations, configured deployment infrastructure
and tested the application through the web interface and MCP client.

## Additional Production Safety Tests

All 15 additional guardrail checks passed in two consecutive production runs.
These cover diet and allergen restrictions, closed restaurants, budget
enforcement, injected description exclusion, user isolation, stale
confirmations and high-value order approval.

These checks are separate from the competition's hidden evaluation.

## Future Improvements

- Reduce database and agent response latency.
- Improve multi-turn constraint preservation.
- Expand multilingual and voice support.
- Improve alternative recommendations for unavailable dishes.
