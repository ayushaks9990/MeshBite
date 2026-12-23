import base64
import json
import os
import time
import uuid
from typing import Annotated, Literal

from app.ai import generate, search, support_tool
from app.ai.agents import Turn, respond
from app.analytics import latency, metrics, report
from app.auth import auth, check, token, verify
from app.customers import create
from app.database import db, one, rows, sql, val
from app.dispatch import distance
from app.drivers import update
from app.menu import dishes, invalidate, menu, save
from app.orders import advance, audit, place, quote
from app.redis import call, geo, get, limit, put
from app.restaurants import discover
from app.tracking import allowed, detail, inbox, stream
from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

app = FastAPI(title="DeliveryMesh AI")
origins = os.getenv(
    "ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
).split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
user = Depends(auth)


class Model(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Point(Model):
    lat: float = Field(ge=-85, le=85)
    lng: float = Field(ge=-180, le=180)


class Location(Point):
    address: str = Field(min_length=2, max_length=180)


class Login(Model):
    email: str = Field(max_length=150, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=120)


class Account(Login, Location):
    role: Literal["customer", "driver", "restaurant"]
    name: str = Field(min_length=2, max_length=80)
    cuisine: str = Field(default="Indian", max_length=50)


class Item(Model):
    id: int | None = None
    name: str = Field(min_length=2, max_length=90)
    category: str = Field(min_length=1, max_length=45)
    price: int = Field(gt=0, le=50000)
    tags: str = Field(default="", max_length=140)
    image: str = Field(
        default="bowl",
        max_length=180000,
        pattern=r"^(data:image/(jpeg|png|webp);base64,[a-zA-Z0-9+/=]+|[a-z0-9]+)$",
    )
    veg: bool = True
    available: bool = True


class Cart(Model):
    restaurant: int
    items: dict[int, Annotated[int, Field(ge=1, le=20)]] = Field(min_length=1, max_length=30)


class Checkout(Location, Cart):
    mode: Literal["success", "failure", "delayed"] = "success"
    auto: bool = True
    expected: int = 0


class Review(Model):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(max_length=450)


class Driver(Point):
    online: bool


class Shop(Location):
    name: str = Field(min_length=2, max_length=80)
    cuisine: str = Field(min_length=2, max_length=40)
    prep: int = Field(ge=1, le=120)
    opened: bool


class Zone(Point):
    name: str = Field(min_length=2, max_length=60)
    radius: float = Field(gt=0, le=50)


class Profile(Model):
    name: str = Field(min_length=2, max_length=80)
    active: bool


@app.exception_handler(IntegrityError)
def conflict(request, exc):
    return JSONResponse({"detail": "Record conflicts with an existing entry"}, 409)


class Telemetry:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.monotonic()

        async def response(message):
            if message["type"] == "http.response.start":
                latency.labels(
                    getattr(scope.get("route"), "path", "other"), str(message["status"])
                ).observe(time.monotonic() - start)
                message["headers"].append((b"x-replica", os.getenv("REPLICA", "render").encode()))
            await send(message)

        await self.app(scope, receive, response)


app.add_middleware(Telemetry)


@app.get("/health")
def health():
    with db.begin() as c:
        check(val(c, "select count(*) from delivery_zones") > 0, "No service areas configured", 503)
        return {"ok": True}


@app.get("/metrics")
def prom():
    return Response(metrics(), media_type="text/plain")


def throttle(request):
    key = request.headers.get("x-real-ip", request.client.host)
    check(limit("auth:" + key, 40) != 0, "Please wait before trying again", 429)


@app.post("/api/login")
def login(b: Login, request: Request):
    throttle(request)
    with db.begin() as c:
        row = one(c, "select id,password from users where email=%s and active", b.email.lower())
        check(row and verify(b.password, row["password"]), "Incorrect email or password", 401)
        return dict(token=token(row["id"]))


@app.post("/api/register")
def register(b: Account, request: Request):
    throttle(request)
    check(not b.email.lower().endswith("@mesh.test"), "Reserved email domain", 422)
    with db.begin() as c:
        uid = create(c, b)
        audit(c, uid, None, "registered")
    if b.role == "restaurant":
        invalidate(uid)
    if b.role != "customer":
        geo(b.role + "s", uid, b.lat, b.lng)
    return dict(token=token(uid), id=uid)


@app.post("/api/demo")
def demo(request: Request):
    throttle(request)
    check(os.getenv("DEMO_MODE", "1") == "1", "Demo disabled")
    with db.begin() as c:
        acct = Account(
            name="Guest",
            email=f"{uuid.uuid4()}@mesh.test",
            password=uuid.uuid4().hex,
            role="customer",
            lat=22.552,
            lng=88.353,
            address="Park Street, Kolkata",
        )
        return dict(token=token(create(c, acct, True)))


@app.get("/api/me")
def me(u=user):
    with db.begin() as c:
        if u["role"] == "customer":
            u["addresses"] = rows(
                c, "select * from addresses where customer=%s order by id desc limit 20", u["id"]
            )
        if u["role"] == "driver":
            u["profile"] = one(c, "select * from drivers where id=%s", u["id"])
        if u["role"] == "restaurant":
            u["profile"] = one(c, "select * from restaurants where id=%s", u["id"])
        u["notifications"] = rows(
            c, "select * from notifications where recipient=%s order by id desc limit 12", u["id"]
        )
        return u


@app.post("/api/addresses")
def address(b: Location, u=user):
    check(u["role"] == "customer")
    with db.begin() as c:
        return val(
            c,
            "insert into addresses(customer,address,lat,lng) values(%s,%s,%s,%s) returning id",
            u["id"],
            b.address,
            b.lat,
            b.lng,
        )


@app.get("/api/restaurants")
def restaurants(
    lat: float = Query(22.552, ge=-85, le=85), lng: float = Query(88.353, ge=-180, le=180)
):
    version = call("get", "catalog:version") or "0"
    key = f"nearby:{version}:{lat:.4f}:{lng:.4f}"
    body = call("get", key)
    if body is None:
        body = json.dumps(discover(lat, lng), separators=(",", ":"))
        call("set", key, body, ex=8)
    return Response(body, media_type="application/json")


@app.post("/api/chat")
def chat(turn: Turn, u=user):
    return respond(u, turn)


def local_cards(shops):
    ids = {r["id"] for r in shops if r["nearby"]}
    return [d for d in dishes() if d["restaurant"] in ids]


@app.get("/api/dishes")
def list_dishes(
    lat: float = Query(22.552, ge=-85, le=85), lng: float = Query(88.353, ge=-180, le=180)
):
    return JSONResponse(local_cards(discover(lat, lng)))


@app.get("/api/areas")
def areas():
    with db.begin() as c:
        data = rows(c, "select id, name, lat, lng, radius from delivery_zones order by id")
    # Older installations stored the first five neighbourhoods without their city.
    for area in data:
        if (
            area["name"] in {"Park Street", "Salt Lake", "Howrah", "Ballygunge", "New Town"}
            and distance(area, dict(lat=22.552, lng=88.353)) < 25
        ):
            area["name"] += ", Kolkata"
    return data


@app.get("/api/storefront")
def storefront(lat: float = Query(..., ge=-85, le=85), lng: float = Query(..., ge=-180, le=180)):
    version = call("get", "catalog:version") or "0"
    key = f"store:{version}:{lat}:{lng}"
    cached = call("get", key)
    if cached is not None:
        return Response(cached, media_type="application/json")
    covered = any(distance(dict(lat=lat, lng=lng), z) <= z["radius"] for z in areas())
    shops = [r for r in discover(lat, lng) if r["nearby"]] if covered else []
    body = json.dumps(
        dict(shops=shops, dishes=local_cards(shops) if shops else []), separators=(",", ":")
    )
    call("set", key, body, ex=15)
    return Response(body, media_type="application/json")


@app.get("/api/photos/{mid}")
def photo(mid: int):
    with db.begin() as c:
        data = val(c, "select image from menu_items where id=%s and available", mid)
    check(data and data.startswith("data:image/"), "Image unavailable", 404)
    header, body = data.split(",", 1)
    try:
        content = base64.b64decode(body, validate=True)
    except ValueError:
        check(False, "Invalid image", 404)
    return Response(
        content,
        media_type=header[5:].split(";")[0],
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=60"},
    )


@app.get("/api/menu/{rid}")
def foods(rid: int):
    return JSONResponse(menu(rid))


@app.get("/api/reviews/{rid}")
def reviews(rid: int):
    with db.begin() as c:
        return rows(
            c,
            "select rating,comment from reviews where restaurant=%s order by order_id desc limit 25",
            rid,
        )


@app.post("/api/menu/{rid}")
def edit(rid: int, b: Item, u=user):
    check(u["role"] == "admin" or (u["role"] == "restaurant" and u["id"] == rid))
    with db.begin() as c:
        mid = save(c, rid, b)
        check(mid, "Dish unavailable", 404)
        audit(c, u["id"], None, f"menu {mid}")
    invalidate(rid)
    return mid


@app.put("/api/restaurants/{rid}")
def edit_shop(rid: int, b: Shop, u=user):
    check(u["role"] == "admin" or (u["role"] == "restaurant" and u["id"] == rid))
    with db.begin() as c:
        check(
            val(
                c,
                "update restaurants set name=%s,cuisine=%s,prep=%s,opened=%s,lat=%s,lng=%s,address=%s where id=%s returning id",
                b.name,
                b.cuisine,
                b.prep,
                b.opened,
                b.lat,
                b.lng,
                b.address,
                rid,
            ),
            "Missing restaurant",
            404,
        )
    invalidate(rid)
    geo("restaurants", rid, b.lat, b.lng)
    return True


@app.put("/api/drivers/{uid}")
def driver(uid: int, b: Driver, u=user):
    check(u["role"] == "admin" or (u["role"] == "driver" and uid == u["id"]))
    with db.begin() as c:
        update(c, uid, b)
    return True


@app.get("/api/cart")
def cart(u=user):
    return get(f"cart:{u['id']}")


@app.put("/api/cart")
def save_cart(b: Cart | None = None, u=user):
    check(u["role"] == "customer")
    put(f"cart:{u['id']}", b.model_dump() if b else None, 86400)
    return True


@app.post("/api/quote")
def estimate(b: Checkout, u=user):
    check(u["role"] == "customer")
    with db.begin() as c:
        return quote(c, b)[0]


@app.post("/api/orders")
def order(b: Checkout, idempotency_key: str = Header(min_length=8, max_length=120), u=user):
    check(u["role"] == "customer")
    with db.begin() as c:
        oid = place(c, u["id"], b, idempotency_key)
    call("delete", f"cart:{u['id']}")
    return dict(id=oid)


@app.get("/api/orders")
def orders(u=user, offset: int = Query(0, ge=0)):
    where = "" if u["role"] == "admin" else "where o." + u["role"] + "=%s"
    args = () if not where else (u["id"],)
    with db.begin() as c:
        return rows(
            c,
            f"""select o.id,o.status,o.total,o.fee,o.created,o.auto,r.name shop,
        (select string_agg(qty::text||' × '||name,', ') from order_items where order_id=o.id) summary
        from orders o join restaurants r on o.restaurant=r.id {where} order by o.id desc limit 50 offset %s""",
            *args,
            offset,
        )


@app.get("/api/orders/{oid}")
def show(oid: int, u=user):
    return detail(u, oid)


app.websocket("/ws/inbox")(inbox)
app.websocket("/ws/{oid}")(stream)


@app.post("/api/orders/{oid}/{action}")
def transition(oid: int, action: str, u=user):
    permitted = dict(
        customer=["cancel"],
        restaurant=["accepted", "reject", "preparing", "ready"],
        driver=[
            "driver_assigned",
            "decline",
            "picked_up",
            "out_for_delivery",
            "delivered",
            "simulate",
        ],
        admin=[
            "cancel",
            "reject",
            "accepted",
            "preparing",
            "ready",
            "decline",
            "driver_assigned",
            "simulate",
            "picked_up",
            "out_for_delivery",
            "delivered",
        ],
    )
    check(action in permitted[u["role"]])
    with db.begin() as c:
        o = one(c, "select * from orders where id=%s for update", oid)
        check(o and allowed(u, o), "Order unavailable", 404)
        advance(c, o, action, u["id"])
    if action == "decline" and u["role"] == "driver":
        return {"released": True}
    return detail(u, oid)


@app.post("/api/review/{oid}")
def review(oid: int, b: Review, u=user):
    with db.begin() as c:
        o = one(
            c,
            "select restaurant from orders where id=%s and customer=%s and status='delivered'",
            oid,
            u["id"],
        )
        check(o)
        sql(c, "insert into reviews values(%s,%s,%s,%s)", oid, o["restaurant"], b.rating, b.comment)
    invalidate(o["restaurant"])
    return True


@app.get("/api/search")
def find(
    q: str = Query(min_length=2, max_length=250),
    lat: float = Query(22.552, ge=-85, le=85),
    lng: float = Query(88.353, ge=-180, le=180),
    u=user,
):
    return search(u, q, [s["id"] for s in discover(lat, lng) if s["nearby"]])


@app.get("/api/support/{oid}")
def support(oid: int, q: str = Query("Explain status", max_length=180), u=user):
    o = detail(u, oid)
    hints = {
        "pending_payment": "Waiting for the payment simulator. Delayed callbacks take at least eight seconds.",
        "confirmed": "Waiting for the restaurant to accept.",
        "accepted": "Waiting for the kitchen to start preparing.",
        "preparing": "Searching for nearby drivers. Unsuccessful dispatch triggers a refund.",
        "driver_offered": "Waiting for a driver response. Offers expire after 30 seconds.",
        "driver_assigned": "Waiting for the kitchen to mark your food ready.",
        "ready": "Your food is ready for pickup.",
        "out_for_delivery": "The driver is on the way.",
    }
    hint = hints.get(o["status"], o["reason"] or o["status"].replace("_", " "))
    tool = support_tool(u["id"], q)
    if tool == "payment_details":
        hint = f"Simulated payment · ₹{o['total']} including ₹{o['fee']} delivery · {o['payment']}."
    if tool == "delivery_estimate" and o["status"] not in (
        "delivered",
        "cancelled",
        "refunded",
        "payment_failed",
        "refund_pending",
    ):
        hint += f" Original estimate {o['eta']} minutes. Simulation time is accelerated."
    return dict(
        tool=tool,
        status=o["status"],
        message=hint,
        elapsed=int(time.time() - o["updated"]),
        payment=o["payment"],
    )


@app.get("/api/insights/{rid}")
def insights(rid: int, u=user):
    check(u["role"] == "admin" or (u["role"] == "restaurant" and u["id"] == rid))
    data = reviews(rid)
    with db.begin() as c:
        top = rows(
            c,
            "select a.name,sum(qty) units from order_items a join orders o on o.id=a.order_id where o.restaurant=%s and o.status='delivered' group by a.name order by 2 desc limit 4",
            rid,
        )
    result = (
        generate(
            u["id"],
            'Summarize recurring review themes and suggest one improvement in JSON {"summary":"..."} without invented facts.',
            data,
        )
        if data
        else {}
    )
    return dict(
        top=top,
        summary=str(
            result.get("summary")
            or f"{len(data)} recent reviews, {sum(d['rating'] <= 3 for d in data)} rated 3 or lower."
        ),
    )


@app.get("/api/stats")
def stats(u=user):
    check(u["role"] != "customer")
    with db.begin() as c:
        return report(c, u)


@app.get("/api/admin")
def admin(u=user):
    check(u["role"] == "admin")
    with db.begin() as c:
        return dict(
            users=rows(
                c,
                "select u.id,u.role,u.name,u.email,u.active,u.sample,d.online,d.lat,d.lng from users u left join drivers d on u.id=d.id order by u.id desc",
            ),
            zones=rows(c, "select * from delivery_zones order by id"),
        )


@app.put("/api/admin/{uid}")
def manage(uid: int, b: Profile, u=user):
    check(u["role"] == "admin" and uid != u["id"])
    with db.begin() as c:
        check(
            not val(
                c,
                "select 1 from orders where %s in (customer,driver,restaurant) and status not in ('delivered','refunded','cancelled','payment_failed')",
                uid,
            )
            or b.active,
            "Resolve active orders first",
            409,
        )
        sql(c, "update users set name=%s,active=%s where id=%s", b.name, b.active, uid)
        audit(c, u["id"], None, f"update account {uid}")
    invalidate(uid)
    return True


@app.post("/api/zones")
def zone(b: Zone, uid: int = 0, u=user):
    check(u["role"] == "admin")
    with db.begin() as c:
        params = (b.name, b.lat, b.lng, b.radius)
        if uid:
            changed = val(
                c,
                "update delivery_zones set name=%s,lat=%s,lng=%s,radius=%s where id=%s returning id",
                *params,
                uid,
            )
            check(changed, "Unknown service area", 404)
        else:
            changed = val(
                c,
                "insert into delivery_zones(name,lat,lng,radius) values(%s,%s,%s,%s) returning id",
                *params,
            )
    call("incr", "catalog:version")
    return changed


@app.post("/api/traffic")
def traffic(
    mode: Literal["success", "failure", "delayed"] = "success",
    count: int = Query(1, ge=1, le=10),
    u=user,
):
    check(u["role"] == "admin")
    ids = []
    with db.begin() as c:
        for i in range(count):
            item = one(
                c,
                "select m.*,r.address,r.lat,r.lng from menu_items m join restaurants r on r.id=m.restaurant join users u on u.id=r.id where m.available and r.opened and u.sample and u.active order by random() limit 1",
            )
            check(item, "No demo menu", 409)
            uid = val(
                c,
                "select id from users where sample and email like 'customer%%' and active order by random() limit 1",
            )
            check(uid, "No sample customer", 409)
            b = Checkout(
                address=item["address"],
                lat=item["lat"],
                lng=item["lng"],
                restaurant=item["restaurant"],
                items={item["id"]: 1},
                mode=mode,
            )
            b.expected = quote(c, b)[0]["total"]
            ids.append(place(c, uid, b, str(uuid.uuid4())))
    return ids
