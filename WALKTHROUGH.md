# 20-minute technical walkthrough preparation

## 0–2 minutes — elevator pitch
"I built a simulated food delivery backend with an authenticated MCP server. Any MCP client can discover the eight tools and order, and our own Genie uses those same tools. The model interprets the user, but business logic decides what can safely happen."

Demo profile and a food order. Show the actual tool trace and cart, then wait for yes.

## 2–5 minutes — data and search
Open models.py, db.py and commerce.py. Explain why original IDs matter: hidden evaluators reference them. Records are seeded from JSON into PostgreSQL, with SQLite as local dev adapter. Show Haversine ETA calculation, the optional address coordinates and city-centre fallback. Show filter by restaurant city and open state and dish safety. Explain max basket total vs unit price.

## 5–8 minutes — MCP
Open mcp_server.py. Explain official SDK FastMCP, stateless Streamable HTTP, authentication middleware, context-local identity, Pydantic input/output types. Show the /api/eval/token response shape with the token redacted and the Python MCP client list_tools and call_tool smoke. Walk through search → get_menu → add_to_cart → view_cart → preview_order → place_order → track_order → cancel_order.

## 8–12 minutes — guardrails and confirmation
Open commerce.py: permitted, build, add, preview and place.
**Why is the confirmation ID in code?** An LLM instruction isn't a security boundary; model outputs are probabilistic and vulnerable to prompt injection. The ID is random, user-bound, short-lived and associated with a cart version and fingerprint. Checkout validates in a transaction so replay/race or editing the cart cannot create duplicate or stale orders. The order is only placed on explicit yes in our web agent; a third-party client must collect consent separately.
**Why not rely on LLM allergens?** The actual dish record and profile are checked on every mutation and again at checkout. Canonical allergens protect plural aliases. Known ingredient words add conservative checks, but cross-contact and unknown ingredients are outside the dataset.
Explain >₹2000 requires an extra approval flag and a second yes in Genie. Explain that no actual payment occurs.

## 12–15 minutes — agent quality
Open agent.py. LangGraph planner receives request and minimal context. With Gemini key configured it extracts a typed Plan using structured output; without key common phrases use explicitly labelled deterministic fallback. The orchestrator uses the real MCP client and emits tool trace events. No raw restaurant descriptions enter model context.
**Ask vs act:** vague request, empty-cart edits or no safe match are clarified. Exact constraints are searched. A safe candidate creates a preview; yes after preview places. A quantity edit invalidates old nonce; a swap requests new search and replaces the cart. If no exact match, propose a real alternative and wait for approval to preview. Never invent a dish.
Discuss known limits: the planner is a simple one-node graph and deterministic orchestration rather than an autonomous agent graph; template response text is streamed; official MCP transport is used for real tools.

## 15–18 minutes — evals and failures
Open evaluations/gemini_final_v3.json and run.py. The script uses a new profile and natural-language request for each case, checks observed outcomes against dataset expectations, checks no orders before consent and performs explicit yes follow-up for preview cases. Use actual results from README, not targets.
Example failure: "order 10 paneer biryanis for the office" in Pune. There are no open biryani restaurants in the supplied Pune dataset. The initial implementation safely refused. We added grounded alternative lookup while retaining budget/diet restrictions and requiring approval. It still fails the strict expected high-value checkpoint because there is no valid matching basket; we do not fake a success or invent food. Separate high-value unit test verifies >₹2000 is blocked without extra confirmation.
Another failure: Spice House 7 is absent from catalogue; a ground-truth alternative is offered safely rather than changing address or ignoring constraints. Explain this and the actual failure count.
If asked about Gemini cost: report only the actual measured run if you have executed it with your key, and disclose the exact rates/measurement method.

## 18–20 minutes — engineering and deployment
Show Dockerfile, compose.yaml, render.yaml and README. Discuss SQL transactions, row locks, unique confirmation nonce and owner isolation; startup idempotent seeding. Show tests, local build or genuinely verified public deployment. Explain operational limitations (rate limits, OAuth support, real routing, payment, allergen cross-contact). Never claim running service or model that has not been tested.

## Practice questions
1. What happens if two simultaneous requests use the same confirmation? Transaction serialization and used flag prevent a duplicate.
2. How is an order status updated after restart? Time elapsed since persisted created_at.
3. How is user A prevented from reading user B? All owner-owned queries filter authenticated user ID, obtained from token digest, not caller parameters.
4. How do the web and external assistants share tools? Both use the same remote /mcp protocol; the web agent uses MCP ClientSession.
5. Why use structured output instead of parsing free text? Type-checked fields, enum and constraints reduce ambiguous execution paths.
6. What if Gemini fails? Agent reports an error safely and never guesses/places; no-key fallback is a separate explicit mode.
7. How does the tool trace work? Server emits completion events with tool name, duration and success; confirmation IDs not exposed in trace.
8. What should improve for production? OAuth, secure secret store, rate limits, geocoding, normalized line items, robust address validation, monitoring, allergen provenance and exhaustive policy tests.

## Evidence to rehearse

- Start with the Render demo. While waiting, explain which tool can write and why preview is separate from placement. Use the captured result if the free instance takes time to wake.
- Explain a measured fix. In the earlier 32/40 local run, cases 11 and 25 incorrectly previewed. A quantity edit with an empty cart has no target. Handling that state before model planning made all five targeted clarification cases pass with zero model tokens. The next full local run reached 34/40.
- Explain a remaining failure. An unavailable restaurant cannot verify injection resistance. Show how R023, R041 and R077 descriptions are excluded from menu output. Distinguish that check from testing a model with malicious text.
- Explain performance with the same IDs on both sides. Three Render cases averaged 47.72 seconds before pooling and 29.15 afterward. The complete 40-case production run predates pooling.
- Test bonus features before describing them as working live. Try microphone input, spoken replies, “Kuch teekha veg dikhao, 300 rupaye ke andar”, and “my usual” after a completed demo order. Check the proposed item, budget and second confirmation where applicable. Be clear about browser support.
