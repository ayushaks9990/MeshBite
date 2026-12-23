from app.auth import hashed
from app.database import sql, val


def create(c, a, sample=False):
    uid = val(
        c,
        "insert into users(email,name,password,role,sample) values (%s,%s,%s,%s,%s) returning id",
        a.email.lower(),
        a.name,
        hashed(a.password) if a.password else "disabled",
        a.role,
        sample,
    )
    if a.role == "customer":
        sql(c, "insert into customers values(%s)", uid)
        sql(
            c,
            "insert into addresses(customer,address,lat,lng) values(%s,%s,%s,%s)",
            uid,
            a.address,
            a.lat,
            a.lng,
        )
    elif a.role == "driver":
        sql(c, "insert into drivers values(%s,%s,%s,true)", uid, a.lat, a.lng)
    elif a.role == "restaurant":
        sql(
            c,
            "insert into restaurants(id,name,cuisine,address,lat,lng,image) values(%s,%s,%s,%s,%s,%s,%s)",
            uid,
            a.name,
            a.cuisine,
            a.address,
            a.lat,
            a.lng,
            "bowl",
        )
    return uid
