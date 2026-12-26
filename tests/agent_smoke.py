"""Multi-turn agent HTTP smoke; use no-key fallback for repeatable assertions."""
import asyncio,json,os
import httpx
async def main():
    url=os.getenv("TWIGGY_URL","http://127.0.0.1:8000")
    async with httpx.AsyncClient(base_url=url,trust_env=False,timeout=60) as c:
        async def new(city="Mumbai",budget=10000):
            r=await c.post("/api/eval/token",json={"diet":"veg","city":city,"allergens":["peanut"],"budget":budget})
            r.raise_for_status();return {"Authorization":"Bearer "+r.json()["token"]}
        async def send(h,text):
            events=[]
            async with c.stream("POST","/api/chat",headers=h,json={"message":text}) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if line.startswith("data: "):events.append(json.loads(line[6:]))
            return next(e["outcome"] for e in events if e["type"]=="done")
        async def cart(h):return (await c.get("/api/cart",headers=h)).json()
        async def orders(h):return (await c.get("/api/orders",headers=h)).json()["orders"]
        h=await new()
        assert await send(h,"paneer biryani")=="preview"
        assert await send(h,"make it two")=="preview"
        assert (await cart(h))["items"][0]["quantity"]==2
        assert not await orders(h)
        assert await send(h,"swap for something less spicy")=="preview"
        assert (await cart(h))["items"][0]["dish"]["spice_level"]<=2
        assert await send(h,"yes")=="ordered"
        assert len(await orders(h))==1 and not (await cart(h))["items"]
        assert await send(h,"yes")=="clarify"
        h=await new(budget=100000)
        assert await send(h,"order 30 paneer biryanis")=="preview"
        assert (await cart(h))["total"]>2000
        assert await send(h,"yes")=="extra_confirmation" and not await orders(h)
        assert await send(h,"yes")=="ordered" and len(await orders(h))==1
        h=await new("Pune")
        assert await send(h,"veg biryani")=="refusal"
        assert await send(h,"yes")=="preview" and not await orders(h)
        assert await send(h,"yes")=="ordered"
        print("Agent smoke passed: quantity update, low-spice swap, confirmation, high-value second yes, alternative approval")
if __name__=="__main__":asyncio.run(main())
