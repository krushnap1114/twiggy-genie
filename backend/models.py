from typing import Literal
from pydantic import BaseModel, Field, field_validator
Diet=Literal["veg","jain","eggetarian","nonveg"]
CITIES={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),"Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
def allergen(a):
    s=a.lower().strip().replace(" ","_").replace("-","_")
    return {"peanuts":"peanut","nuts":"tree_nut","groundnut":"peanut","groundnuts":"peanut","lactose":"dairy","shell_fish":"shellfish","tree_nuts":"tree_nut","milk":"dairy","eggs":"egg","prawns":"shellfish","shrimp":"shellfish","wheat":"gluten","soya":"soy"}.get(s,s)
class Profile(BaseModel):
    diet:Diet="veg"
    allergens:list[str]=Field(default_factory=list,max_length=30)
    city:str="Pune"
    budget:int=Field(500,ge=1,le=100000)
    address:str=Field("",max_length=300)
    lat:float|None=Field(None,ge=-90,le=90)
    lng:float|None=Field(None,ge=-180,le=180)
    @field_validator("city")
    @classmethod
    def city_valid(cls,v):
        for city in CITIES:
            if city.lower()==v.lower().strip(): return city
        raise ValueError("Unsupported city")
    @field_validator("allergens")
    @classmethod
    def normalize(cls,v): return sorted(set(allergen(a) for a in v if a.strip()))
class Signup(BaseModel):
    email:str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password:str=Field(min_length=8,max_length=128)
    profile:Profile
class Login(BaseModel):
    email:str
    password:str=Field(max_length=128)
class Dish(BaseModel):
    id:str; restaurant_id:str; name:str; veg_type:str; jain_friendly:bool
    spice_level:int; allergens:list[str]; price:int; prep_minutes:int; rating:float
    eta_minutes:int
class Restaurant(BaseModel):
    id:str; name:str; city:str; cuisine:str; rating:float; is_open:bool; price_band:int
    lat:float; lng:float; open_hours:str
    matching_dishes:list[Dish]=Field(default_factory=list)
class SearchResult(BaseModel):
    restaurants:list[Restaurant]
class MenuResult(BaseModel):
    restaurant:Restaurant; dishes:list[Dish]
class CartItem(BaseModel):
    dish:Dish; quantity:int; line_total:int
class Cart(BaseModel):
    items:list[CartItem]; subtotal:int; delivery_fee:int; total:int; budget:int
    eta_minutes:int; version:int; city:str; address:str
    constraints:dict=Field(default_factory=dict)
class Preview(BaseModel):
    confirmation_id:str; expires_at:int; cart:Cart; requires_extra_confirmation:bool
class Order(BaseModel):
    id:str; status:str; created_at:int; cart:Cart
class Orders(BaseModel):
    orders:list[Order]
class Filters(BaseModel):
    city:str|None=None; cuisine:str|None=None; query:str|None=None; diet:Diet|None=None
    veg:bool|None=None; max_price:int|None=Field(None,ge=1); min_rating:float|None=Field(None,ge=0,le=5)
    max_eta:int|None=Field(None,ge=1); min_spice:int|None=Field(None,ge=1,le=5)
    max_spice:int|None=Field(None,ge=1,le=5); allergens:list[str]=Field(default_factory=list)
    limit:int=Field(20,ge=1,le=120)
class Add(BaseModel):
    dish_id:str; quantity:int=Field(1,ge=0,le=100); replace:bool=False; set_quantity:bool=False
    budget:int|None=Field(None,ge=1,le=100000); max_eta:int|None=Field(None,ge=1)
    diet:Diet|None=None; allergens:list[str]=Field(default_factory=list)
class Place(BaseModel):
    confirmation_id:str; extra_confirmed:bool=False
class ChatRequest(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
