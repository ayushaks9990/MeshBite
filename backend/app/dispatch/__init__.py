from math import asin, cos, radians, sin, sqrt

from app.database import one, rows
from app.redis import near, reserve


def distance(a, b):
    lat, lng = radians(a["lat"]), radians(a["lng"])
    y, x = radians(b["lat"]), radians(b["lng"])
    return 12742 * asin(
        min(1, sqrt(sin((y - lat) / 2) ** 2 + cos(lat) * cos(y) * sin((x - lng) / 2) ** 2))
    )


def candidate(c, o):
    shop = one(c, "select * from restaurants where id=%s", o["restaurant"])
    nearby = set(near("drivers", shop["lat"], shop["lng"], 12))
    drivers = rows(
        c,
        """select d.*, (select count(*) from driver_assignments a where a.driver=d.id and a.status='done') jobs
    from drivers d join users u on u.id=d.id where d.online and u.active and u.sample=%s
    and not exists(select 1 from driver_assignments a where a.driver=d.id and (a.status in ('offered','active') or a.order_id=%s))""",
        o["auto"],
        o["id"],
    )

    def rank(d):
        km = distance(shop, d)
        return (
            km + abs(km * 3 - shop["prep"]) * 0.08 + d["jobs"] * 0.02,
            d["id"] not in nearby,
            d["id"],
        )

    for d in sorted(drivers, key=rank):
        if distance(shop, d) > 12:
            continue
        did = d["id"]
        if not one(c, "select id from drivers where id=%s and online for update skip locked", did):
            continue
        if reserve(did, o["id"]) != 0:
            return did
