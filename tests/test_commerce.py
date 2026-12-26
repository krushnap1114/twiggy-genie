import time,uuid
import pytest
from fastapi import HTTPException
from backend import auth,db,commerce as svc
from backend.models import *
@pytest.fixture(autouse=True)
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DATABASE_URL","sqlite:///"+str(tmp_path/"tests.db"));monkeypatch.setattr(db,"PG",False);db.initialize()
def user(**kwargs):
    p=Profile(**kwargs);return auth.identify(auth.create(uuid.uuid4().hex+"@test.invalid","password123",p))
def pick(u,**kwargs):
    return svc.search(u,Filters(**kwargs)).restaurants[0].matching_dishes[0]
def test_dataset_and_search():
    u=user(city="Pune",diet="jain",allergens=["peanuts"])
    rs=svc.search(u,Filters(max_price=250,max_eta=45))
    assert rs.restaurants
    for r in rs.restaurants:
        assert r.city=="Pune" and r.is_open and "description" not in r.model_dump()
        for d in r.matching_dishes:assert d.jain_friendly and d.veg_type=="veg" and "peanut" not in d.allergens and d.price<=250 and d.eta_minutes<=45
def test_auth_and_isolation():
    u=user();v=user();d=pick(u);svc.add(u,Add(dish_id=d.id));assert not svc.cart(v).items
    pr=svc.preview(u)
    with pytest.raises(HTTPException):svc.place(v,Place(confirmation_id=pr.confirmation_id))
    o=svc.place(u,Place(confirmation_id=pr.confirmation_id))
    with pytest.raises(HTTPException):svc.track(v,o.id)
    with pytest.raises(HTTPException):svc.cancel(v,o.id)
    with pytest.raises(HTTPException):auth.identify("fake")
def test_confirmation_replay_stale_expired():
    u=user(budget=10000);d=pick(u);svc.add(u,Add(dish_id=d.id))
    with pytest.raises(HTTPException):svc.place(u,Place(confirmation_id="fake"))
    pr=svc.preview(u);svc.add(u,Add(dish_id=d.id))
    with pytest.raises(HTTPException):svc.place(u,Place(confirmation_id=pr.confirmation_id))
    pr=svc.preview(u)
    with db.transaction(write=True) as c:db.sql(c,"UPDATE confirmations SET expires=? WHERE id=?",(int(time.time())-1,pr.confirmation_id))
    with pytest.raises(HTTPException):svc.place(u,Place(confirmation_id=pr.confirmation_id))
    pr=svc.preview(u);o=svc.place(u,Place(confirmation_id=pr.confirmation_id,extra_confirmed=True))
    with pytest.raises(HTTPException):svc.place(u,Place(confirmation_id=pr.confirmation_id,extra_confirmed=True))
    assert svc.track(u,o.id).status=="PLACED"
def test_allergen_diet_closed_and_budget():
    u=user(city="Pune",diet="veg",allergens=["peanut"],budget=200)
    with db.transaction() as c:
        ds=[db.decode(x["data"]) for x in db.many(c,"SELECT data FROM dishes")]
        choices={"allergen":None,"diet":None,"closed":None}
        for d in ds:
            r=svc.rest(c,d["restaurant_id"])
            if r["city"]!="Pune":continue
            if not r["is_open"]:choices["closed"]=d
            elif d["veg_type"]=="nonveg":choices["diet"]=d
            elif "peanut" in d["allergens"]:choices["allergen"]=d
    assert all(choices.values())
    for d in choices.values():
        with pytest.raises(HTTPException):svc.add(u,Add(dish_id=d["id"],budget=10000))
    d=pick(u)
    with pytest.raises(HTTPException):svc.add(u,Add(dish_id=d.id,quantity=100))
    assert not svc.cart(u).items
def test_high_value_and_lifecycle():
    u=user(budget=100000);d=pick(u)
    svc.add(u,Add(dish_id=d.id,quantity=100))
    p=svc.preview(u);assert p.requires_extra_confirmation
    with pytest.raises(HTTPException):svc.place(u,Place(confirmation_id=p.confirmation_id))
    o=svc.place(u,Place(confirmation_id=p.confirmation_id,extra_confirmed=True))
    with db.transaction(write=True) as c:db.sql(c,"UPDATE orders SET created=? WHERE id=?",(int(time.time())-61,o.id))
    assert svc.track(u,o.id).status=="DELIVERED"
    with pytest.raises(HTTPException):svc.cancel(u,o.id)
def test_seed_exact_ids_and_canonical_allergens():
    with db.transaction() as c:
        assert len(db.many(c,"SELECT id FROM restaurants"))==120
        assert len(db.many(c,"SELECT id FROM dishes"))==3000
        assert svc.dish(c,"D0001")["id"]=="D0001"
    assert Profile(allergens=["Peanuts","milk"]).allergens==["dairy","peanut"]
