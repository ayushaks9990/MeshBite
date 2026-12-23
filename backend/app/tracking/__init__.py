import asyncio
import os
import time

import redis.asyncio as ar
from app.auth import check, identify
from app.database import db, one, rows
from fastapi import HTTPException, WebSocket, WebSocketDisconnect


def allowed(u, o):
    return u["role"] == "admin" or o.get(u["role"]) == u["id"]


def detail(uid, oid):
    u = identify(uid) if isinstance(uid, str) else uid
    with db.begin() as c:
        o = one(
            c,
            """select o.*,r.name as shop,r.lat as shop_lat,r.lng as shop_lng,
        d.lat driver_lat,d.lng driver_lng,u.name driver_name,p.status payment,
        exists(select 1 from reviews where order_id=o.id) reviewed
        from orders o join restaurants r on o.restaurant=r.id join payments p on p.order_id=o.id
        left join drivers d on d.id=o.driver left join users u on u.id=d.id where o.id=%s""",
            oid,
        )
        check(o and allowed(u, o), "Order unavailable", 404)
        if o["status"] not in ("driver_assigned", "ready", "picked_up", "out_for_delivery"):
            o.update(driver_lat=None, driver_lng=None)
        if u["role"] == "driver" and o["status"] not in (
            "driver_assigned",
            "ready",
            "picked_up",
            "out_for_delivery",
        ):
            o.update(lat=None, lng=None, address="Private")
        for field in ("ikey", "fingerprint"):
            o.pop(field)
        o["items"] = rows(c, "select * from order_items where order_id=%s", oid)
        o["history"] = rows(
            c,
            "select action,created from audit_logs where order_id=%s and action!='driver notified' order by id",
            oid,
        )
        return o


async def stream(ws: WebSocket, oid: int):
    await ws.accept()
    client = pub = None
    try:
        token = await asyncio.wait_for(ws.receive_text(), 8)
        initial = await asyncio.to_thread(detail, token, oid)
        await ws.send_json(initial)
        if os.getenv("REDIS_URL"):
            try:
                client = ar.from_url(os.environ["REDIS_URL"], socket_connect_timeout=0.5)
                pub = client.pubsub()
                await pub.subscribe(f"delivery:updates:{oid}")
            except Exception:
                pub = None
        last = time.time()
        while True:
            try:
                if pub:
                    await pub.get_message(ignore_subscribe_messages=True, timeout=1)
                else:
                    await asyncio.sleep(1)
            except Exception:
                pub = None
                continue
            await asyncio.sleep(0.08)
            o = await asyncio.to_thread(detail, token, oid)
            if o != initial or time.time() - last > 15:
                await ws.send_json(o)
                initial = o
                last = time.time()
            if o["status"] in ("delivered", "refunded", "cancelled", "payment_failed"):
                await ws.close()
                break
    except (TimeoutError, HTTPException):
        await ws.close(1008)
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        if pub:
            await pub.aclose()
        if client:
            await client.aclose()


async def inbox(ws: WebSocket):
    await ws.accept()
    client = pub = None
    try:
        token = await asyncio.wait_for(ws.receive_text(), 8)
        user = await asyncio.to_thread(identify, token)
        if not os.getenv("REDIS_URL"):
            await ws.close()
            return
        client = ar.from_url(os.environ["REDIS_URL"], socket_connect_timeout=1)
        pub = client.pubsub()
        await pub.subscribe(f"notifications:{user['id']}")
        while True:
            event = await pub.get_message(ignore_subscribe_messages=True, timeout=12)
            await asyncio.to_thread(identify, token)
            await ws.send_json({"refresh": bool(event)})
    except (TimeoutError, HTTPException):
        await ws.close(1008)
    except (WebSocketDisconnect, RuntimeError, OSError, ar.RedisError):
        pass
    finally:
        if pub:
            await pub.aclose()
        if client:
            await client.aclose()
