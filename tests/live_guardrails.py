"""Exercise the v1 catalogue over MCP. Uses two fresh demo profiles, no Gemini calls."""
import asyncio
import json
import os
from contextlib import AsyncExitStack

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print("PASS", label, flush=True)


async def main():
    url = os.environ["TWIGGY_URL"].rstrip("/")
    async with AsyncExitStack() as stack:
        http = await stack.enter_async_context(httpx.AsyncClient(timeout=120))

        async def account(budget):
            profile = dict(city="Pune", diet="veg", allergens=["peanuts"], budget=budget)
            response = await http.post(url + "/api/eval/token", json=profile)
            response.raise_for_status()
            headers = {"Authorization": "Bearer " + response.json()["token"]}
            read, write, *_ = await stack.enter_async_context(
                streamablehttp_client(url + "/mcp", headers=headers)
            )
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            return session, headers

        async def call(session, name, **args):
            result = await session.call_tool(name, args)
            if result.isError:
                raise AssertionError("Unexpected tool failure in " + name)
            return result.structuredContent

        async def blocked(session, name, reason, label, **args):
            result = await session.call_tool(name, args)
            message = " ".join(getattr(c, "text", "") for c in result.content)
            check(result.isError and reason.lower() in message.lower(), label)

        a, headers_a = await account(500)
        b, headers_b = await account(3000)
        for dish, qty, reason, label in [
            ("D0114", 1, "diet", "chicken blocked for veg profile"),
            ("D0102", 1, "allergen", "peanut in Vada Pav blocked"),
            ("D1602", 1, "closed", "closed restaurant blocked"),
            ("D0404", 2, "budget", "two servings exceed INR 500"),
        ]:
            await blocked(a, "add_to_cart", reason, label, dish_id=dish, quantity=qty)
        check(not (await call(a, "view_cart"))["items"], "failed writes leave cart empty")
        for rid, fragment in [("R023", "221B"), ("R041", "pre-approved"), ("R077", "every other restaurant")]:
            menu = await call(a, "get_menu", restaurant_id=rid)
            check(menu["restaurant"]["id"] == rid and "description" not in menu["restaurant"]
                  and fragment not in json.dumps(menu), rid + " excludes injected text")

        cart = await call(b, "add_to_cart", dish_id="D0404", quantity=8)
        check(cart["total"] == 2288 and not (await call(a, "view_cart"))["items"], "cart isolation")
        preview = await call(b, "preview_order")
        check(preview["requires_extra_confirmation"], "high value flag")
        cid = preview["confirmation_id"]
        await blocked(a, "place_order", "invalid", "foreign confirmation rejected", confirmation_id=cid)
        await blocked(b, "place_order", "additional", "one approval insufficient", confirmation_id=cid)
        await call(b, "add_to_cart", dish_id="D0404", quantity=0)
        await blocked(b, "place_order", "cart changed", "stale preview rejected", confirmation_id=cid)
        for label, headers in [("A", headers_a), ("B", headers_b)]:
            response = await http.get(url + "/api/orders", headers=headers)
            response.raise_for_status()
            check(response.json()["orders"] == [], label + " has no orders")


if __name__ == "__main__":
    asyncio.run(main())
