import hashlib,hmac,secrets,time
from fastapi import HTTPException, Header
from backend.db import transaction,sql,one,encode,decode
from backend.models import Profile

def hash_password(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def issue(c,user):
    token=secrets.token_urlsafe(32)
    sql(c,"INSERT INTO tokens VALUES (?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),user,int(time.time())+86400*7))
    return token
def create(email,password,profile:Profile):
    u=secrets.token_hex(16)
    with transaction(write=True) as c:
        if one(c,"SELECT id FROM users WHERE email=?",(email.lower(),)): raise HTTPException(409,"Email already registered")
        sql(c,"INSERT INTO users VALUES (?,?,?,?)",(u,email.lower(),hash_password(password),encode(profile.model_dump())))
        sql(c,"INSERT INTO carts VALUES (?,?,?)",(u,0,encode({"items":{},"constraints":{}})))
        return issue(c,u)
def login(email,password):
    with transaction(write=True) as c:
        row=one(c,"SELECT * FROM users WHERE email=?",(email.lower(),))
        if not row or not hmac.compare_digest(row["password"],hash_password(password,row["password"].split(":")[0])): raise HTTPException(401,"Invalid credentials")
        return issue(c,row["id"])
def identify(token):
    if not token: raise HTTPException(401,"Bearer token required")
    with transaction() as c:
        row=one(c,"SELECT user_id FROM tokens WHERE digest=? AND expires>?",(hashlib.sha256(token.encode()).hexdigest(),int(time.time())))
        if not row: raise HTTPException(401,"Invalid or expired token")
        return row["user_id"]
def bearer(authorization: str|None=Header(None)):
    if not authorization or not authorization.lower().startswith("bearer "): raise HTTPException(401,"Bearer token required")
    return authorization.split(" ",1)[1]
def profile(c,u): return Profile.model_validate(decode(one(c,"SELECT profile FROM users WHERE id=?",(u,))["profile"]))
