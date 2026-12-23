import hashlib
import json
import time

from app.auth import check
from app.database import one, rows, sql, val
from app.dispatch import distance
from app.redis import call, geo, put, release
from psycopg.types.json import Jsonb

FINISHED = ("delivered", "cancelled", "refunded", "payment_failed")
FLOW = {
    "confirmed": "accepted",
    "accepted": "preparing",
    "driver_offered": "driver_assigned",
    "driver_assigned": "ready",
    "ready": "picked_up",
    "picked_up": "out_for_delivery",
    "out_for_delivery": "delivered",
}


def emit(c, o, topic, delay=0, **extra):
    body = {"status": o["status"], "driver": o.get("driver"), **extra}
    sql(
        c,
        "insert into outbox_events(topic,entity,version,body,due) values(%s,%s,%s,%s,%s)",
        topic,
        o["id"],
        o["version"],
        Jsonb(body),
        time.time() + delay,
    )


def audit(c, uid, oid, action):
    sql(
        c,
        "insert into audit_logs(actor,order_id,action,created) values(%s,%s,%s,%s)",
        uid,
        oid,
        action,
        time.time(),
    )


def schedule(c, o, delay):
    sql(
        c,
        "update orders set due=%s where id=%s",
        time.time() + delay if delay is not None else None,
        o["id"],
    )


def change(c, o, status, delay=None, actor=None):
    now = time.time()
    o.update(status=status, version=o["version"] + 1, updated=now)
    sql(
        c,
        "update orders set status=%s,version=%s,updated=%s,due=%s,driver=%s,reason=%s where id=%s",
        status,
        o["version"],
        now,
        now + delay if delay is not None else None,
        o["driver"],
        o["reason"],
        o["id"],
    )
    audit(c, actor, o["id"], status)
    emit(c, o, "orders.status")


def free(c, o, state):
    if o["driver"]:
        sql(
            c,
            "update driver_assignments set status=%s where order_id=%s and status in ('active','offered')",
            state,
            o["id"],
        )
        release(o["driver"], o["id"])


def cancel(c, o, reason, actor=None):
    check(
        o["status"] not in (*FINISHED, "refund_pending", "out_for_delivery", "picked_up"),
        "Cannot cancel now",
        409,
    )
    free(c, o, "cancelled")
    o["reason"] = reason
    if val(c, "select status from payments where order_id=%s", o["id"]) == "paid":
        change(c, o, "refund_pending", actor=actor)
        emit(c, o, "payments.refunds")
    else:
        sql(c, "update payments set status='void' where order_id=%s", o["id"])
        change(c, o, "cancelled", actor=actor)


def quote(c, b):
    shop = one(
        c,
        "select r.*,u.sample from restaurants r join users u on r.id=u.id where r.id=%s and u.active for share",
        b.restaurant,
    )
    check(shop and shop["opened"], "Restaurant closed", 409)
    check(not b.auto or shop["sample"], "Select manual fulfilment for a registered restaurant", 409)
    zones = rows(c, "select * from delivery_zones")
    zone = next((z for z in zones if distance(b.model_dump(), z) <= z["radius"]), None)
    km = distance(shop, b.model_dump())
    check(zone and km <= 12, "Outside delivery area. Choose a closer pin or add a zone.", 422)
    items = rows(
        c,
        "select * from menu_items where restaurant=%s and id=any(%s) and available for share",
        b.restaurant,
        list(b.items),
    )
    check(len(items) == len(b.items), "An item is no longer available", 409)
    demand = val(
        c,
        "select count(*) from orders where restaurant=%s and status not in ('cancelled','delivered','refunded','payment_failed')",
        b.restaurant,
    )
    supply = val(
        c,
        "select count(*) from drivers d join users u on d.id=u.id where d.online and u.sample=%s and u.active and not exists(select 1 from driver_assignments a where a.driver=d.id and status in ('active','offered'))",
        b.auto,
    )
    put(f"demand:{zone['id']}", demand)
    fee = 20 + round(km * 6) + min(25, max(0, demand - supply) * 5)
    return dict(
        fee=fee,
        eta=shop["prep"] + round(km * 3) + 4 + min(15, demand) + (0 if supply else 10),
        total=sum(i["price"] * b.items[i["id"]] for i in items) + fee,
    ), items


def place(c, uid, b, key):
    fp = hashlib.sha256(json.dumps(b.model_dump(), sort_keys=True).encode()).hexdigest()
    sql(c, "select pg_advisory_xact_lock(872,%s)", uid)
    old = one(c, "select id,fingerprint from orders where customer=%s and ikey=%s", uid, key)
    if old:
        check(old["fingerprint"] == fp, "Retry key already used for a different cart", 409)
        return old["id"]
    bill, items = quote(c, b)
    check(b.expected == bill["total"], "Price changed. Refresh your quote.", 409)
    now = time.time()
    o = one(
        c,
        """insert into orders(customer,restaurant,status,created,updated,total,fee,eta,lat,lng,address,mode,auto,ikey,fingerprint)
    values(%s,%s,'pending_payment',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        uid,
        b.restaurant,
        now,
        now,
        bill["total"],
        bill["fee"],
        bill["eta"],
        b.lat,
        b.lng,
        b.address,
        b.mode,
        b.auto,
        key,
        fp,
    )
    for i in items:
        sql(
            c,
            "insert into order_items values(%s,%s,%s,%s,%s)",
            o["id"],
            i["id"],
            i["name"],
            i["price"],
            b.items[i["id"]],
        )
    sql(c, "insert into payments values(%s,'pending',%s)", o["id"], o["total"])
    audit(c, uid, o["id"], "pending_payment")
    emit(c, o, "orders.created")
    emit(c, o, "orders.status")
    return o["id"]


def advance(c, o, action, actor=None):
    state = o["status"]
    if action == "cancel":
        return cancel(c, o, "Cancelled by user", actor)
    if action == "reject" and state == "confirmed":
        return cancel(c, o, "Restaurant declined", actor)
    if action == "decline" and state == "driver_offered":
        free(c, o, "rejected")
        o["driver"] = None
        change(c, o, "preparing", 0, actor)
        return
    if action == "simulate" and state in ("ready", "picked_up", "out_for_delivery"):
        sql(c, "update orders set auto=true,due=%s where id=%s", time.time(), o["id"])
        return
    check(FLOW.get(state) == action, "Invalid transition", 409)
    if action == "accepted" and val(
        c,
        "select count(*) from order_items a join menu_items i on i.id=a.item join restaurants r on i.restaurant=r.id where a.order_id=%s and (not i.available or not r.opened)",
        o["id"],
    ):
        return cancel(c, o, "Food unavailable", actor)
    if action == "driver_assigned":
        ok = val(
            c,
            "update driver_assignments set status='active' where order_id=%s and status='offered' and expires>%s returning driver",
            o["id"],
            time.time(),
        )
        check(ok, "Offer expired", 409)
        release(ok, o["id"])
    if action == "delivered":
        free(c, o, "done")
    delay = None
    if o["auto"] and action != "delivered":
        delay = 1 if action == "out_for_delivery" else 3
    if action == "preparing":
        delay = None
    change(c, o, action, delay, actor)
    if action == "preparing":
        emit(c, o, "restaurants.accepted")
    if action == "driver_assigned":
        emit(c, o, "drivers.assigned")


def position(c, driver, lat, lng, o=None):
    sql(c, "update drivers set lat=%s,lng=%s where id=%s", lat, lng, driver)
    geo("drivers", driver, lat, lng)
    if o:
        put(f"delivery:location:{o['id']}", dict(lat=lat, lng=lng))
        if call("set", f"sample:{driver}", 1, nx=True, ex=3) or call("ping") is None:
            emit(c, o, "drivers.locations", lat=lat, lng=lng, created=time.time())
        call("publish", f"delivery:updates:{o['id']}", "position")
