"""Smoke test against running services. Creates simulated orders."""

import os
import time
import uuid

import httpx

base = os.getenv("BASE_URL", "http://127.0.0.1:8000")
api = httpx.Client(trust_env=False, base_url=base + "/api/", timeout=90)
api.headers["Authorization"] = "Bearer " + api.post("demo").raise_for_status().json()["token"]
shop = api.get("restaurants").raise_for_status().json()[0]
food = api.get(f"menu/{shop['id']}").raise_for_status().json()[0]
ids = []
for mode in ["success", "failure", "delayed"]:
    b = dict(
        restaurant=shop["id"],
        items={food["id"]: 2},
        mode=mode,
        address="Park Street",
        lat=22.552,
        lng=88.353,
    )
    b["expected"] = api.post("quote", json=b).raise_for_status().json()["total"]
    key = {"Idempotency-Key": str(uuid.uuid4())}
    oid = api.post("orders", headers=key, json=b).raise_for_status().json()["id"]
    assert api.post("orders", headers=key, json=b).json()["id"] == oid
    ids.append(oid)
for _ in range(105):
    details = [api.get(f"orders/{oid}").raise_for_status().json() for oid in ids]
    states = [o["status"] for o in details]
    print(states, flush=True)
    if states == ["delivered", "payment_failed", "delivered"]:
        break
    time.sleep(1)
assert states == ["delivered", "payment_failed", "delivered"]
assert len(set(o["driver"] for o in details if o["driver"])) == 2
print("PASS")
