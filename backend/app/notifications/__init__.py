import time

from app.database import sql
from app.redis import call, put


def notify(c, o, body):
    for uid in {o["customer"], o["restaurant"], body.get("driver")} - {None}:
        sql(
            c,
            "insert into notifications(recipient,order_id,message,created) values(%s,%s,%s,%s)",
            uid,
            o["id"],
            body["status"],
            time.time(),
        )
    put(f"order:status:{o['id']}", o["status"])
    call("publish", f"delivery:updates:{o['id']}", o["status"])
    for uid in {o["customer"], o["restaurant"], body.get("driver")} - {None}:
        call("publish", f"notifications:{uid}", str(o["id"]))
