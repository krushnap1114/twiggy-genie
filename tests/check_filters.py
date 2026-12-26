import sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.agent import Plan,normalize_search
from evaluations.run import save_report
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/"test.json"
    for n in (1,2):
        save_report(f,{"reply":"₹300","n":n})
        assert json.loads(f.read_text(encoding="utf-8"))=={"reply":"₹300","n":n}
for msg,diet,exclude in [('a vegetarian dinner without dairy under 350','veg','dairy'),('jain food, gluten free','jain','gluten'),('get me a light jain lunch','jain',None)]:
    p=normalize_search(Plan(query=msg,cuisine="vegetarian"),msg,{})
    assert not p.query and not p.cuisine and p.diet==diet
    assert not exclude or exclude in p.allergens
assert normalize_search(Plan(query='nice'),'something nice',{}).action=='clarify'
print("PASS UTF-8 and search filter tests")
