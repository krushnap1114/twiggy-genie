"""Run with python -m tests.search_regression or directly from project root."""
import sys, asyncio, os, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import agent,auth,db
from backend.models import Profile
from unittest.mock import patch
async def wrong_model(state):
    return {"plan":{"action":"search","query":"something spicy vegetarian","cuisine":"Vegetarian","min_spice":4,"diet":"veg","allergens":["peanut"],"budget":300},"model":"mock","input_tokens":0,"output_tokens":0}
async def check():
    token=auth.create("test@local.example","testing123",Profile(city="Pune",diet="veg",budget=500))
    uid=auth.identify(token)
    with patch.object(agent,"planner",wrong_model):
        async def turn(msg):
            return [e async for e in agent.stream(uid,token,msg)]
        events=await turn("I want something spicy and vegetarian under ₹300. I am allergic to peanuts.")
        print([e["name"] for e in events if e["type"]=="tool"])
        assert events[-1]["outcome"]=="preview",events[-2:]
        cart=next(e["cart"] for e in events if e["type"]=="cart")
        assert cart["total"]<=300 and "peanut" in cart["constraints"]["allergens"]
        for item in cart["items"]:
            d=item["dish"]
            assert d["veg_type"]=="veg" and d["spice_level"]>=4 and "peanut" not in d["allergens"]
        assert not agent.history(uid).get("last_order")
        assert sum(e.get("name")=="search_restaurants" for e in events)==1
        assert agent.normalize_search(agent.Plan(query="noodles"),"spicy noodles",{}).query=="noodles"
        print(d["name"],d["allergens"],d["spice_level"])
        print("PASS",cart["total"])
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
