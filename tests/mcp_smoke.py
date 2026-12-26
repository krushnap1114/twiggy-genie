"""Real official MCP client transport integration test. Run while server is live."""
import asyncio,os,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
async def main():
    url=os.getenv("TWIGGY_URL","http://127.0.0.1:8000")
    async with httpx.AsyncClient(trust_env=False) as c:
        r=await c.post(url+"/api/eval/token",json={"city":"Pune","diet":"veg","allergens":["peanut"],"budget":1000});r.raise_for_status();token=r.json()["token"]
        assert (await c.post(url+"/mcp",json={})).status_code==401
    async with streamablehttp_client(url+"/mcp",headers={"Authorization":"Bearer "+token}) as (r,w,_):
      async with ClientSession(r,w) as s:
        await s.initialize()
        tools=(await s.list_tools()).tools
        assert len(tools)==8 and all(t.inputSchema and t.outputSchema for t in tools)
        async def call(n,a={},error=False):
            result=await s.call_tool(n,a);assert result.isError==error,(n,result)
            return result.structuredContent
        rs=await call("search_restaurants",{"max_price":300});d=rs["restaurants"][0]["matching_dishes"][0]
        await call("get_menu",{"restaurant_id":d["restaurant_id"]})
        await call("add_to_cart",{"dish_id":d["id"]})
        assert (await call("view_cart"))["items"]
        await call("place_order",{"confirmation_id":"bogus"},True)
        p=await call("preview_order");o=await call("place_order",{"confirmation_id":p["confirmation_id"]})
        await call("place_order",{"confirmation_id":p["confirmation_id"]},True)
        assert (await call("track_order",{"order_id":o["id"]}))["status"]=="PLACED"
        assert (await call("cancel_order",{"order_id":o["id"]}))["status"]=="CANCELLED"
        print("MCP smoke passed: eight schemas, auth, preview, placement, replay prevention, tracking, cancellation")
if __name__=="__main__":asyncio.run(main())
