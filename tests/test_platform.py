"""Run against an isolated, freshly seeded test database without a concurrent worker."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from app import redis
from app.database import db, one, sql, val
from app.main import app
from app.redis import limit
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from workers.engine import consume, tick
from workers.run import local

client = TestClient(app)
loc = dict(lat=22.552, lng=88.353, address="Test Lane, Kolkata")


def headers(token):
    return {"Authorization": "Bearer " + token}


def account(role="customer"):
    if role == "customer":
        return headers(client.post("/api/demo").raise_for_status().json()["token"])
    b = dict(
        **loc,
        email=uuid.uuid4().hex + "@example.org",
        password="Testing-234",
        name="Test " + role,
        role=role,
    )
    r = client.post("/api/register", json=b).raise_for_status().json()
    return headers(r["token"]), r["id"]


def drain():
    for _ in range(300):
        if not local():
            return
    raise AssertionError("Unbounded events")


def cart(h, mode="success", shop=None):
    rid = shop or client.get("/api/restaurants").json()[0]["id"]
    food = client.get("/api/menu/" + str(rid)).json()[0]
    b = dict(**loc, restaurant=rid, items={str(food["id"]): 1}, auto=not shop, mode=mode)
    b["expected"] = client.post("/api/quote", headers=h, json=b).raise_for_status().json()["total"]
    return b


def place(h, b, key=None):
    return client.post(
        "/api/orders", headers={**h, "Idempotency-Key": key or uuid.uuid4().hex}, json=b
    )


def detail(h, oid):
    return client.get("/api/orders/" + str(oid), headers=h).raise_for_status().json()


def act(h, oid, action):
    return client.post(f"/api/orders/{oid}/{action}", headers=h)


def test_01_seed():
    with db.begin() as c:
        for table, n in [
            ("restaurants", 100),
            ("customers", 30),
            ("drivers", 88),
            ("addresses", 50),
            ("food_categories", 12),
            ("orders", 505),
            ("reviews", 300),
            ("menu_items", 1060),
            ("delivery_zones", 9),
        ]:
            assert val(c, "select count(*) from " + table) == n


def test_retry_race():
    h = account()
    b = cart(h)
    key = uuid.uuid4().hex
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda _: place(h, b, key).raise_for_status().json()["id"], range(12)))
    assert len(set(ids)) == 1
    assert place(h, {**b, "address": "Changed"}, key).status_code == 409
    assert place(h, {**b, "expected": 1}).status_code == 409


def test_ownership_and_websocket():
    a, b = account(), account()
    oid = place(a, cart(a)).json()["id"]
    assert client.get("/api/orders/" + str(oid), headers=b).status_code == 404
    assert act(b, oid, "cancel").status_code == 404
    assert act(a, oid, "delivered").status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/" + str(oid)) as ws:
            ws.send_text(b["Authorization"][7:])
            ws.receive_json()
    assert client.get("/api/admin", headers=a).status_code == 403
    assert client.get("/api/support/" + str(oid), headers=b).status_code == 404


def test_failure_delayed_and_cancel():
    h = account()
    oid = place(h, cart(h, "failure")).json()["id"]
    delayed = place(h, cart(h, "delayed")).json()["id"]
    drain()
    assert detail(h, oid)["status"] == "payment_failed"
    assert detail(h, delayed)["status"] == "pending_payment"
    act(h, delayed, "cancel").raise_for_status()
    with db.begin() as c:
        sql(c, "update outbox_events set due=0 where entity=%s", delayed)
    drain()
    assert detail(h, delayed)["status"] == "cancelled"


def test_crash_after_commit_duplicate_callback():
    h = account()
    oid = place(h, cart(h)).json()["id"]
    drain()
    with db.begin() as c:
        e = one(c, "select * from outbox_events where entity=%s and topic='payments.completed'", oid)
        consume(c, "lifecycle", e)
        consume(c, "lifecycle", {**e, "id": -e["id"]})
        assert (
            val(c, "select count(*) from audit_logs where order_id=%s and action='confirmed'", oid)
            == 1
        )
    act(h, oid, "cancel").raise_for_status()
    drain()
    assert detail(h, oid)["payment"] == "refunded"


def test_redis_offline(monkeypatch):
    monkeypatch.setattr(redis, "cache", None)
    h = account()
    oid = place(h, cart(h)).json()["id"]
    drain()
    assert detail(h, oid)["payment"] == "paid"


def test_limits_and_cart():
    h = account()
    b = cart(h)
    stored = {k: b[k] for k in ("restaurant", "items")}
    assert client.put("/api/cart", headers=h, json=stored).is_success
    assert client.get("/api/cart", headers=h).json() == stored
    assert client.put(
        "/api/cart", headers={**h, "Content-Type": "application/json"}, content="null"
    ).is_success
    assert client.get("/api/cart", headers=h).json() is None
    key = uuid.uuid4().hex
    assert limit(key, 1) == 1 and limit(key, 1) == 0


def test_manual_dispatch_refund_and_review():
    r, rid = account("restaurant")
    d, did = account("driver")
    d2, did2 = account("driver")
    h = account()
    item = dict(name="Paneer tikka", price=149, category="Indian", tags="spicy high protein")
    assert client.post(f"/api/menu/{rid}", headers=h, json=item).status_code == 403
    client.post(f"/api/menu/{rid}", headers=r, json=item).raise_for_status()
    b = cart(h, shop=rid)
    ids = [place(h, b).json()["id"] for _ in range(3)]
    drain()
    act(r, ids[2], "reject").raise_for_status()
    for oid in ids[:2]:
        act(r, oid, "accepted").raise_for_status()
        act(r, oid, "preparing").raise_for_status()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: drain(), range(4)))
    a, b = [detail(h, i)["driver"] for i in ids[:2]]
    assert a != b and {a, b} == {did, did2}
    drivers = {did: d, did2: d2}
    assert detail(h, ids[2])["status"] == "refunded"
    assert act(drivers[a], ids[1], "driver_assigned").status_code == 404
    act(drivers[a], ids[0], "decline").raise_for_status()
    act(drivers[b], ids[1], "driver_assigned").raise_for_status()
    act(r, ids[1], "ready").raise_for_status()
    for action in ["picked_up", "out_for_delivery", "delivered"]:
        act(drivers[b], ids[1], action).raise_for_status()
    assert detail(h, ids[1])["driver_lat"] is None
    client.post(
        "/api/review/" + str(ids[1]), headers=h, json=dict(rating=4, comment="Good")
    ).raise_for_status()
    assert client.get("/api/insights/" + str(rid), headers=r).json()["top"][0]["units"] == 1
    with db.begin() as c:
        sql(c, "update orders set due=0 where id=%s", ids[0])
    tick()
    assert detail(h, ids[0])["driver"] == b
    with db.begin() as c:
        sql(c, "update driver_assignments set expires=0 where order_id=%s", ids[0])
        sql(c, "update orders set due=0 where id=%s", ids[0])
    tick()
    assert detail(h, ids[0])["driver"] is None
    for _ in range(6):
        with db.begin() as c:
            sql(c, "update orders set due=0 where id=%s and due is not null", ids[0])
        tick()
    drain()
    assert detail(h, ids[0])["status"] == "refunded"


def test_search_and_admin():
    h = account()
    data = client.get("/api/search?q=spicy+veg+under+200", headers=h).raise_for_status().json()
    assert data["items"] and all(
        i["veg"] and i["price"] <= 200 and "spicy" in i["tags"].lower() for i in data["items"]
    )
    admin = headers(
        client.post(
            "/api/login", json={"email": "admin@mesh.test", "password": os.environ["ADMIN_PASSWORD"]}
        )
        .raise_for_status()
        .json()["token"]
    )
    for path in ["admin", "stats", "me"]:
        client.get("/api/" + path, headers=admin).raise_for_status()
    assert len(client.post("/api/traffic?count=2", headers=admin).raise_for_status().json()) == 2
    assert "dm_http_seconds" in client.get("/metrics").text


def test_full_retry_and_dead_letter(monkeypatch):
    from workers import run

    drain()
    h = account()
    oid = place(h, cart(h)).json()["id"]
    with db.begin() as c:
        eid = val(c, "select id from outbox_events where entity=%s and topic='orders.created'", oid)
    real = run.consume

    def failing(c, group, e):
        if e["id"] == eid and group == "creation":
            raise ValueError("controlled failure")
        real(c, group, e)

    monkeypatch.setattr(run, "consume", failing)
    for _ in range(5):
        with db.begin() as c:
            sql(c, "update outbox_events set due=0 where id=%s", eid)
        drain()
    with db.begin() as c:
        assert (
            val(c, "select count(*) from outbox_events where topic='events.dlq' and entity=%s", oid)
            == 1
        )
        assert val(c, "select attempts from outbox_events where id=%s", eid) == 4
    assert detail(h, oid)["status"] == "pending_payment"
    assert act(h, oid, "cancel").is_success


def test_support_budget_and_ownership():
    h = account()
    oid = place(h, cart(h)).json()["id"]
    r = client.get(f"/api/support/{oid}?q=payment", headers=h).raise_for_status().json()
    assert r["tool"] == "payment_details"
    meals = (
        client.get("/api/search?q=vegetarian+for+two+under+500", headers=h).raise_for_status().json()
    )
    assert meals["quantity"] == 2
    assert all(m["veg"] and m["price"] * 2 <= 500 for m in meals["items"])


def ask(h, message, **extra):
    return client.post(
        "/api/chat",
        headers=h,
        json=dict(message=message, lat=loc["lat"], lng=loc["lng"], **extra),
    )


def test_miso_filters_and_followups(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    h = account()
    a = ask(h, "Veg for two under ₹500").raise_for_status().json()
    assert a["agent"] == "Menu guide" and a["quantity"] == 2 and a["source"] == "Local"
    assert a["items"] and all(i["veg"] and i["price"] * 2 <= 500 for i in a["items"])
    b = ask(h, "Cheaper", context=a["context"]).raise_for_status().json()
    assert b["quantity"] == 2 and all(i["veg"] for i in b["items"])
    prices = [i["price"] for i in b["items"]]
    assert prices == sorted(prices) and prices[0] <= a["items"][0]["price"]
    assert not ask(h, "Veg for two under ₹10").json()["items"]
    assert not ask(h, "Nut-free meal").json()["items"]
    without = ask(h, "burger without chicken").json()["items"]
    assert without and all("chicken" not in i["name"].lower() for i in without)
    assert ask(h, "hi", user_id=99).status_code == 422


def test_miso_is_read_only_and_owner_scoped(monkeypatch):
    import app.ai.agents as agents

    monkeypatch.setattr(agents, "generate", lambda *args: pytest.fail("Order data reached model"))
    h = account()
    oid = place(h, cart(h)).raise_for_status().json()["id"]
    before = detail(h, oid)["status"]
    assert ask({}, "track my order").status_code == 401
    assert ask(account("driver")[0], "track my order").status_code == 403
    assert ask(account(), f"track DM-{oid}").status_code == 404
    assert ask(h, "Track my order").json()["order_id"] == oid
    assert "₹" in ask(h, f"Payment DM-{oid}").json()["message"]
    assert ask(h, f"Cancel DM-{oid}").json()["agent"] == "Miso"
    assert detail(h, oid)["status"] == before


def test_miso_savings_uses_current_prices():
    h = account()
    dishes = client.get("/api/dishes").raise_for_status().json()
    d = next(i for i in dishes if i["featured_rank"] == 2)
    payload = {str(d["id"]): 2}
    b = ask(h, "Save on my cart", cart=payload).raise_for_status().json()
    swap = b["items"][0]
    assert swap["veg"] == d["veg"] and swap["restaurant"] == d["restaurant"]
    assert swap["price"] < d["price"]
    assert f"₹{2 * (d['price'] - swap['price'])}" in b["message"]
    assert client.get("/api/cart", headers=h).json() is None
    other = next(i for i in dishes if i["restaurant"] != d["restaurant"])
    payload[str(other["id"])] = 1
    assert ask(h, "Compare cart", cart=payload).status_code == 409


def test_groq_contract_and_fallback(monkeypatch):
    import json as codec

    import httpx

    monkeypatch.setenv("GROQ_API_KEY", "mock-key")
    h = account()
    expected = []

    def model(url, *, headers, json, timeout):
        assert headers["Authorization"] == "Bearer mock-key" and timeout <= 8
        data = codec.loads(json["messages"][1]["content"])
        assert set(data) == {"query", "menu"}
        assert set(data["menu"][0]) == {"id", "name", "price", "veg", "tags"}
        expected.append(data["menu"][-1]["id"])
        output = {
            "ids": [-1, 999999999, expected[0]],
            "question": "Would you prefer faster delivery or cheaper options?",
        }
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": codec.dumps(output)}}]},
        )

    monkeypatch.setattr(httpx, "post", model)
    a = ask(h, "vegetarian pizza").raise_for_status().json()
    assert a["source"] == "Groq" and a["items"][0]["id"] == expected[0]
    assert all(i["veg"] and i["id"] < 999999999 for i in a["items"])
    assert a["message"].endswith("cheaper options?")

    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("provider timeout")

    monkeypatch.setattr(httpx, "post", timeout)
    b = ask(h, "veg pizza").raise_for_status().json()
    assert b["source"] == "Local" and b["items"]


def test_featured_and_uploaded_images():
    import base64
    from pathlib import Path

    dishes = client.get("/api/dishes").raise_for_status().json()
    featured = [d for d in dishes if d["featured_rank"] is not None]
    assert len(featured) == len(set(d["image"] for d in featured)) == 12
    for d in featured:
        assert Path(f"frontend/public/food/{d['image']}.jpg").is_file()
    h, rid = account("restaurant")
    photo = Path("frontend/public/food/pick0.jpg").read_bytes()
    data = dict(
        name="New special",
        category="Rice",
        price=150,
        image="data:image/jpeg;base64," + base64.b64encode(photo).decode(),
    )
    mid = client.post(f"/api/menu/{rid}", headers=h, json=data).raise_for_status().json()
    card = next(i for i in client.get("/api/dishes").json() if i["id"] == mid)
    assert card["image"] == f"upload-{mid}"
    assert client.get(f"/api/photos/{mid}").content == photo
    data.update(id=mid, available=False)
    client.post(f"/api/menu/{rid}", headers=h, json=data).raise_for_status()
    assert client.get(f"/api/photos/{mid}").status_code == 404
    assert not any(i["id"] == mid for i in client.get("/api/dishes").json())


def test_city_boundaries_and_checkout():
    h = account()
    cities = client.get("/api/areas").raise_for_status().json()
    used = set()
    for city in [cities[0], *cities[5:9]]:
        pin = {k: city[k] for k in ("lat", "lng")}
        data = client.get("/api/storefront", params=pin).raise_for_status().json()
        ids = {r["id"] for r in data["shops"]}
        assert len(ids) >= 20 and not used.intersection(ids)
        assert all(d["restaurant"] in ids for d in data["dishes"])
        used |= ids
        pizza = next(d for d in data["dishes"] if d["featured_rank"] == 1)
        quote = dict(
            **pin,
            address=city["name"],
            restaurant=pizza["restaurant"],
            items={pizza["id"]: 1},
            auto=True,
        )
        assert (
            client.post("/api/quote", headers=h, json=quote).raise_for_status().json()["total"]
            >= pizza["price"]
        )
    assert client.post("/api/quote", headers=h, json={**quote, **loc}).status_code == 422
    assert client.get("/api/storefront?lat=0&lng=0").json() == {"shops": [], "dishes": []}
