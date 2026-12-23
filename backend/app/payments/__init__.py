import time

from app.database import sql, val
from app.orders import change, emit


def payment(c, o, topic):
    oid = o["id"]
    if topic == "payments.refunds" and o["status"] == "refund_pending":
        sql(
            c,
            "insert into refunds values(%s,%s,%s) on conflict do nothing",
            oid,
            o["total"],
            time.time(),
        )
        sql(c, "update payments set status='refunded' where order_id=%s", oid)
        change(c, o, "refunded")
    elif o["status"] == "pending_payment":
        if topic == "orders.created":
            emit(c, o, "payments.requested", 8 if o["mode"] == "delayed" else 0)
        elif topic == "payments.requested":
            if val(
                c,
                "update payments set status=%s where order_id=%s and status='pending' returning order_id",
                "failed" if o["mode"] == "failure" else "paid",
                oid,
            ):
                emit(c, o, "payments.completed")
        elif topic == "payments.completed":
            paid = val(c, "select status from payments where order_id=%s", oid)
            if paid == "paid":
                change(c, o, "confirmed", 3 if o["auto"] else None)
            elif paid == "failed":
                change(c, o, "payment_failed")
