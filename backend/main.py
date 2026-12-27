import os, json, asyncio, secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from backend import auth,db,commerce as svc
from backend.models import *
from backend.mcp_server import mcp,BearerMiddleware
from backend.agent import stream

@asynccontextmanager
async def lifespan(app):
    db.start_pool()
    try:
        db.initialize()
        async with mcp.session_manager.run():
            yield
    finally:
        db.stop_pool()

mcp_app=mcp.streamable_http_app()
app=FastAPI(title="Twiggy Commerce API",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("ALLOWED_ORIGINS","http://localhost:5173,http://localhost:8000").split(","),allow_credentials=False,allow_methods=["GET","POST","PUT"],allow_headers=["Authorization","Content-Type"])
def user(token=Depends(auth.bearer)):return auth.identify(token)
@app.get("/api/health")
def health():return {"status":"ok"}
@app.post("/api/signup")
def signup(s:Signup):return {"token":auth.create(s.email,s.password,s.profile)}
@app.post("/api/login")
def login(s:Login):return {"token":auth.login(s.email,s.password)}
@app.post("/api/eval/token")
def eval_token(p:Profile):
    if os.getenv("ENABLE_EVAL_TOKENS","true").lower()!="true":raise HTTPException(404)
    return {"token":auth.create(secrets.token_hex(12)+"@eval.invalid",secrets.token_urlsafe(24),p)}
@app.get("/api/profile",response_model=Profile)
def get_profile(u=Depends(user)):
    with db.transaction() as c:return auth.profile(c,u)
@app.put("/api/profile",response_model=Profile)
def update_profile(p:Profile,u=Depends(user)):
    with db.transaction(u,True) as c:
        db.sql(c,"UPDATE users SET profile=? WHERE id=?",(db.encode(p.model_dump()),u))
        db.sql(c,"UPDATE carts SET version=version+1,data=? WHERE user_id=?",(db.encode({"items":{},"constraints":{}}),u))
        db.sql(c,"UPDATE confirmations SET used=1 WHERE user_id=?",(u,))
        db.sql(c,"DELETE FROM conversations WHERE user_id=?",(u,))
    return p
@app.post("/api/restaurants/search",response_model=SearchResult)
def search(f:Filters,u=Depends(user)):return svc.search(u,f)
@app.get("/api/restaurants/{rid}/menu",response_model=MenuResult)
def menu(rid:str,u=Depends(user)):return svc.menu(u,rid)
@app.get("/api/cart",response_model=Cart)
def cart(u=Depends(user)):return svc.cart(u)
@app.post("/api/cart",response_model=Cart)
def add(a:Add,u=Depends(user)):return svc.add(u,a)
@app.post("/api/orders/preview",response_model=Preview)
def preview(u=Depends(user)):return svc.preview(u)
@app.post("/api/orders",response_model=Order)
def place(a:Place,u=Depends(user)):return svc.place(u,a)
@app.get("/api/orders",response_model=Orders)
def orders(u=Depends(user)):return svc.orders(u)
@app.get("/api/orders/{oid}",response_model=Order)
def track(oid:str,u=Depends(user)):return svc.track(u,oid)
@app.post("/api/orders/{oid}/cancel",response_model=Order)
def cancel(oid:str,u=Depends(user)):return svc.cancel(u,oid)
@app.get("/api/orders/{oid}/events")
async def tracking(oid:str,u=Depends(user)):
    svc.track(u,oid)
    async def events():
        last=None
        while True:
            o=svc.track(u,oid)
            if o.status!=last:
                yield "data: "+o.model_dump_json()+"\n\n";last=o.status
            if o.status in ("DELIVERED","CANCELLED"):break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.post("/api/chat")
async def chat(r:ChatRequest,token=Depends(auth.bearer)):
    u=auth.identify(token)
    async def events():
        try:
            async for e in stream(u,token,r.message):yield "data: "+json.dumps(e,ensure_ascii=False)+"\n\n"
        except Exception as e:
            yield "data: "+json.dumps({"type":"error","text":"Genie unavailable: "+str(e)[:200]})+"\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
dist=Path(__file__).resolve().parents[1]/"frontend"/"dist"
if dist.exists():
    app.mount("/assets",StaticFiles(directory=dist/"assets"),name="assets")
    @app.get("/")
    def index():return FileResponse(dist/"index.html")
else:
    @app.get("/")
    def index():return {"app":"Twiggy Genie","docs":"/docs","mcp":"/mcp"}
app.mount("/",BearerMiddleware(mcp_app))
