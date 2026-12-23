import time

from app.database import db, one, sql, val
from app.dispatch import candidate
from app.kafka import GROUPS
from app.notifications import notify
from app.orders import FLOW, advance, cancel, change, position, schedule
from app.payments import payment


def dispatch(c, o):
    if o["attempts"] >= 5:
        return cancel(c, o, "No driver available")
    driver = candidate(c, o)
    sql(c, "update orders set attempts=attempts+1 where id=%s", o["id"])
    if driver and val(
        c,
        "insert into driver_assignments(order_id,driver,status,started,expires) values(%s,%s,'offered',%s,%s) on conflict do nothing returning id",
        o["id"],
        driver,
        time.time(),
        time.time() + 30,
    ):
        o["driver"] = driver
        change(c, o, "driver_offered", 2 if o["auto"] else 30)
    else:
        schedule(c, o, 4)


def consume(c, group, e):
    if GROUPS[group] != e["topic"]:
        return
    if not val(
        c,
        "insert into processed_events values(%s,%s) on conflict do nothing returning 1",
        group,
        e["id"],
    ):
        return
    b = e["body"]
    if group == "inspection":
        sql(
            c,
            "insert into audit_logs(action,created) values(%s,%s)",
            f"DLQ {b['failed_id']} {b['group']}",
            time.time(),
        )
        return
    o = one(c, "select * from orders where id=%s for update", e["entity"])
    if not o:
        return
    if group == "notifications":
        notify(c, o, b)
    elif group == "analytics":
        sql(
            c,
            "insert into counters values(%s,1) on conflict(name) do update set count=counters.count+1",
            b["status"],
        )
    elif group == "history":
        sql(
            c,
            "insert into driver_locations(driver,order_id,lat,lng,created) values(%s,%s,%s,%s,%s)",
            b["driver"],
            o["id"],
            b["lat"],
            b["lng"],
            b["created"],
        )
    elif o["version"] == e["version"]:
        if group == "dispatch" and o["status"] == "preparing":
            dispatch(c, o)
        elif group == "delivery":
            sql(
                c,
                "insert into audit_logs(order_id,action,created) values(%s,'driver notified',%s)",
                o["id"],
                time.time(),
            )
        else:
            payment(c, o, e["topic"])


def dead(c, e, group):
    from psycopg.types.json import Jsonb

    if e["topic"] != "events.dlq":
        sql(
            c,
            "insert into outbox_events(topic,entity,version,body,due) values('events.dlq',%s,%s,%s,%s)",
            e["entity"],
            e["version"],
            Jsonb(dict(failed_id=e["id"], group=group)),
            time.time(),
        )


def tick():
    with db.begin() as c:
        o = one(
            c,
            "select * from orders where due<=%s order by due limit 1 for update skip locked",
            time.time(),
        )
        if not o:
            return False
        s = o["status"]
        if s == "preparing":
            dispatch(c, o)
        elif s == "driver_offered":
            expiry = val(
                c,
                "select expires from driver_assignments where order_id=%s and status='offered'",
                o["id"],
            )
            advance(
                c, o, "driver_assigned" if o["auto"] and expiry > time.time() + 0.1 else "decline"
            )
        elif s == "out_for_delivery":
            origin = one(c, "select lat,lng from restaurants where id=%s", o["restaurant"])
            f = min(1, (time.time() - o["updated"]) / 18)
            position(c, o["driver"], *[origin[k] + (o[k] - origin[k]) * f for k in ("lat", "lng")], o)
            if f >= 1:
                advance(c, o, "delivered")
            else:
                schedule(c, o, 0.85)
        elif s in FLOW:
            advance(c, o, FLOW[s])
        else:
            schedule(c, o, None)
        return True
