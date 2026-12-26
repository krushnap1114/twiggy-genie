"""All mutations run in a user-serialized transaction; the model cannot bypass these checks."""
import math, hashlib, secrets, time
from backend import db
from backend.auth import profile
from backend.models import *
from fastapi import HTTPException

def fail(msg,code=400): raise HTTPException(code,msg)
def permitted(d,p,extra_diet=None,extra_allergens=()):
    def diet_ok(diet):
        return (diet=="nonveg" or (diet=="veg" and d["veg_type"]=="veg") or
                (diet=="jain" and d["veg_type"]=="veg" and d["jain_friendly"]) or
                (diet=="eggetarian" and d["veg_type"] in ("egg","veg")))
    # Dataset labels are authoritative; additionally reject obvious ingredient-name conflicts.
    names=d["name"].lower()
    present={allergen(a) for a in d["allergens"]}
    for words,a in [(("peanut",),"peanut"),(("prawn","shrimp","crab"),"shellfish"),(("egg",),"egg"),(("paneer","cheese","milk","butter"),"dairy")]:
        if any(w in names for w in words): present.add(a)
    if p.diet in ("veg","jain","eggetarian") and any(w in names for w in ("chicken","mutton","prawn","crab","fish")): return False
    return diet_ok(p.diet) and (not extra_diet or diet_ok(extra_diet)) and not (present & {allergen(a) for a in [*p.allergens,*extra_allergens]})

def eta(d,r,p):
    lat,lng=(p.lat,p.lng) if p.lat is not None and p.lng is not None else CITIES[p.city]
    a,b=math.radians(lat),math.radians(r["lat"])
    h=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(r["lng"]-lng)/2)**2
    km=6371*2*math.asin(min(1,math.sqrt(h)))
    return d["prep_minutes"]+max(3,math.ceil(km*1.25/22*60))
def rest(c,rid):
    row=db.one(c,"SELECT data FROM restaurants WHERE id=?",(rid,))
    if not row: fail("Restaurant not found",404)
    return db.decode(row["data"])
def dish(c,did):
    row=db.one(c,"SELECT data FROM dishes WHERE id=?",(did,))
    if not row: fail("Dish not found",404)
    return db.decode(row["data"])
def dish_view(d,r,p): return Dish(**d,eta_minutes=eta(d,r,p))
def restaurant_view(r,ds=()): return Restaurant(**{k:v for k,v in r.items() if k!="description"},matching_dishes=list(ds))
def matches(d,r,p,f):
    if not permitted(d,p,f.diet or ("veg" if f.veg else None),f.allergens): return False
    if f.max_price and d["price"]>f.max_price: return False
    if f.min_rating and d["rating"]<f.min_rating: return False
    if f.max_eta and eta(d,r,p)>f.max_eta: return False
    if f.min_spice and d["spice_level"]<f.min_spice: return False
    if f.max_spice and d["spice_level"]>f.max_spice: return False
    if f.query and not all(w in (d["name"]+" "+r["name"]+" "+r["cuisine"]).lower() for w in f.query.lower().split()): return False
    return True
def search(u,f:Filters):
    with db.transaction() as c:
        p=profile(c,u)
        if f.city and f.city.lower()!=p.city.lower(): return SearchResult(restaurants=[])
        rs={r["id"]:r for row in db.many(c,"SELECT data FROM restaurants") if (r:=db.decode(row["data"]))["city"]==p.city and r["is_open"] and (not f.cuisine or f.cuisine.lower() in r["cuisine"].lower()) and (not f.min_rating or r["rating"]>=f.min_rating)}
        found={k:[] for k in rs}
        for row in db.many(c,"SELECT data FROM dishes"):
            d=db.decode(row["data"]); r=rs.get(d["restaurant_id"])
            if r and matches(d,r,p,f): found[r["id"]].append(dish_view(d,r,p))
        out=[restaurant_view(rs[k],sorted(v,key=lambda d:(-d.rating,d.price,d.eta_minutes))[:25]) for k,v in found.items() if v]
        return SearchResult(restaurants=sorted(out,key=lambda r:(-r.rating,r.name))[:f.limit])
def menu(u,rid,f=None):
    f=f or Filters()
    with db.transaction() as c:
        p=profile(c,u); r=rest(c,rid)
        ds=[dish_view(d,r,p) for row in db.many(c,"SELECT data FROM dishes WHERE restaurant_id=?",(rid,)) if matches((d:=db.decode(row["data"])),r,p,f)]
        return MenuResult(restaurant=restaurant_view(r),dishes=ds)
def load_cart(c,u):
    row=db.one(c,"SELECT * FROM carts WHERE user_id=?",(u,))
    return row["version"],db.decode(row["data"])
def build(c,u,version,s,validate=True):
    p=profile(c,u); co=s["constraints"]; items=[]; etas=[]
    for did,q in s["items"].items():
        d=dish(c,did); r=rest(c,d["restaurant_id"])
        if validate:
            if r["city"]!=p.city or not r["is_open"]: fail("Restaurant is closed or outside your city")
            if not permitted(d,p,co.get("diet"),co.get("allergens",[])): fail("Dish conflicts with diet or allergens")
            if co.get("max_eta") and eta(d,r,p)>co["max_eta"]: fail("Delivery ETA exceeds requested limit")
        v=dish_view(d,r,p); etas.append(v.eta_minutes); items.append(CartItem(dish=v,quantity=q,line_total=q*v.price))
    subtotal=sum(i.line_total for i in items); fee=0 # dataset has no fees; clearly documented
    budget=co.get("budget",p.budget)
    return Cart(items=items,subtotal=subtotal,delivery_fee=fee,total=subtotal+fee,budget=budget,eta_minutes=max(etas,default=0),version=version,city=p.city,address=p.address or p.city+" (city-centre demo address)",constraints=co)
def cart(u):
    with db.transaction() as c:
        v,s=load_cart(c,u); return build(c,u,v,s,False)
def add(u,a:Add):
    with db.transaction(u,True) as c:
        v,s=load_cart(c,u)
        if a.replace: s={"items":{},"constraints":{}}
        co=s["constraints"]
        if a.budget is not None: co["budget"]=a.budget
        if a.max_eta is not None: co["max_eta"]=a.max_eta
        if a.diet: co["diet"]=a.diet
        if a.allergens: co["allergens"]=sorted(set(co.get("allergens",[])+a.allergens))
        if a.quantity==0: s["items"].pop(a.dish_id,None)
        else:
            q=a.quantity if a.set_quantity else s["items"].get(a.dish_id,0)+a.quantity
            if q>100: fail("Maximum quantity is 100")
            s["items"][a.dish_id]=q
        result=build(c,u,v+1,s)
        if result.total>result.budget: fail(f"Cart total ₹{result.total} exceeds budget ₹{result.budget}; revise explicitly to continue",409)
        db.sql(c,"UPDATE carts SET version=?,data=? WHERE user_id=?",(v+1,db.encode(s),u))
        return result
def fingerprint(ca): return hashlib.sha256(ca.model_dump_json().encode()).hexdigest()
def preview(u):
    with db.transaction(u,True) as c:
        v,s=load_cart(c,u); ca=build(c,u,v,s)
        if not ca.items: fail("Cart is empty")
        if ca.total>ca.budget: fail("Budget exceeded")
        cid=secrets.token_urlsafe(24); expires=int(time.time())+300
        db.sql(c,"UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u,))
        db.sql(c,"INSERT INTO confirmations VALUES (?,?,?,?,?,?,?)",(cid,u,v,fingerprint(ca),expires,0,int(ca.total>2000)))
        return Preview(confirmation_id=cid,expires_at=expires,cart=ca,requires_extra_confirmation=ca.total>2000)
def place(u,a:Place):
    with db.transaction(u,True) as c:
        conf=db.one(c,"SELECT * FROM confirmations WHERE id=? AND user_id=?",(a.confirmation_id,u))
        if not conf or conf["used"] or conf["expires"]<=int(time.time()): fail("Invalid, expired or consumed confirmation",409)
        v,s=load_cart(c,u); ca=build(c,u,v,s)
        if not ca.items or conf["version"]!=v or conf["fingerprint"]!=fingerprint(ca) or ca.total>ca.budget: fail("Cart changed; preview again",409)
        if ca.total>2000 and not a.extra_confirmed: fail("Additional explicit confirmation required above ₹2,000",409)
        oid="O-"+secrets.token_hex(8); now=int(time.time())
        db.sql(c,"INSERT INTO orders VALUES (?,?,?,?,?)",(oid,u,now,ca.model_dump_json(),0))
        db.sql(c,"UPDATE confirmations SET used=1 WHERE id=?",(a.confirmation_id,))
        db.sql(c,"UPDATE carts SET version=?,data=? WHERE user_id=?",(v+1,db.encode({"items":{},"constraints":{}}),u))
        return Order(id=oid,status="PLACED",created_at=now,cart=ca)
STATUSES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def order_view(row):
    status="CANCELLED" if row["cancelled"] else STATUSES[min(4,max(0,(int(time.time())-row["created"])//15))]
    return Order(id=row["id"],status=status,created_at=row["created"],cart=Cart.model_validate_json(row["data"]))
def track(u,order_id):
    with db.transaction() as c:
        row=db.one(c,"SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,u))
        if not row: fail("Order not found",404)
        return order_view(row)
def orders(u):
    with db.transaction() as c: return Orders(orders=[order_view(row) for row in db.many(c,"SELECT * FROM orders WHERE user_id=? ORDER BY created DESC",(u,))])
def cancel(u,order_id):
    with db.transaction(u,True) as c:
        row=db.one(c,"SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,u))
        if not row: fail("Order not found",404)
        if order_view(row).status not in ("PLACED","ACCEPTED","CANCELLED"): fail("Too late to cancel",409)
        db.sql(c,"UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?",(order_id,u))
        row["cancelled"]=1; return order_view(row)
