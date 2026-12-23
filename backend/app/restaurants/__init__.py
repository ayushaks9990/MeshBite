from app.database import db, rows
from app.dispatch import distance
from app.redis import get, near, put


def discover(lat, lng):
    shops = get("catalog")
    if shops is None:
        with db.begin() as c:
            shops = rows(
                c,
                """select r.*,u.sample,coalesce((select round(avg(rating),1)::float from reviews where restaurant=r.id),0) rating,
            (select min(price) from menu_items where restaurant=r.id and available) minimum,
            (select string_agg(name,' ') from menu_items where restaurant=r.id and available) dishes,
            exists(select 1 from menu_items where restaurant=r.id and available and veg) veg
            from restaurants r join users u on r.id=u.id where u.active order by r.id""",
            )
        put("catalog", shops)
    nearby = set(near("restaurants", lat, lng, 12))
    for s in shops:
        km = distance(s, dict(lat=lat, lng=lng))
        s.update(
            km=round(km, 1), eta=s["prep"] + round(km * 3) + 4, nearby=s["id"] in nearby or km <= 12
        )
    return shops
