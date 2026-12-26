"""No API keys needed. Fail if a quantity-only turn calls the model."""
import asyncio, tempfile, sys, os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import agent,auth,db,commerce
from backend.models import Profile,Filters,Add
async def check():
    with patch.object(agent,"graph",side_effect=AssertionError("unexpected model call")):
        for city in ("Pune","Bengaluru","Mumbai","Delhi","Hyderabad","Chennai"):
            token=auth.create(city+"@local.example","testing123",Profile(city=city,budget=500))
            uid=auth.identify(token)
            async def turn():
                return [e async for e in agent.stream(uid,token,"Make it two.")]
            events=await turn()
            assert events[-1]["outcome"]=="clarify" and events[-1]["tool_calls"]==1,events
            assert not commerce.cart(uid).items and not commerce.orders(uid).orders
            print(city,"empty cart PASS")
            if city=="Pune":
                dishes=[d for r in commerce.search(uid,Filters(max_price=200)).restaurants for d in r.matching_dishes]
                commerce.add(uid,Add(dish_id=dishes[0].id))
                assert (await turn())[-1]["outcome"]=="preview"
                assert commerce.cart(uid).items[0].quantity==2
                commerce.add(uid,Add(dish_id=dishes[1].id,quantity=1,budget=1000))
                before=commerce.cart(uid)
                assert (await turn())[-1]["outcome"]=="clarify" and commerce.cart(uid)==before
                print("single and multiple lines PASS")
if __name__=="__main__":
    import subprocess,time
    with tempfile.TemporaryDirectory() as tmp:
        db.PG=False
        os.environ["DATABASE_URL"]=db.DATABASE_URL="sqlite:///"+str(Path(tmp)/"test.db")
        os.environ["MCP_INTERNAL_URL"]="http://127.0.0.1:18931/mcp"
        proc=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--port","18931"])
        try:
            import httpx
            with httpx.Client(trust_env=False) as client:
                for _ in range(100):
                    try:
                        if client.get("http://127.0.0.1:18931/api/health").is_success:break
                    except httpx.ConnectError:time.sleep(.1)
                else:raise RuntimeError("Server startup failed")
            asyncio.run(check())
        finally:proc.terminate();proc.wait()
