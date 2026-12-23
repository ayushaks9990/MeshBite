from app.auth import check
from app.database import one, sql
from app.orders import position
from app.redis import put


def update(c, uid, b):
    o = one(
        c,
        "select o.* from orders o join driver_assignments a on o.id=a.order_id where a.driver=%s and a.status in ('offered','active') for update of o",
        uid,
    )
    check(not o or b.online, "Complete or decline the current job first", 409)
    position(c, uid, b.lat, b.lng, o)
    sql(c, "update drivers set online=%s where id=%s", b.online, uid)
    put(f"driver:status:{uid}", b.online, 3600)
