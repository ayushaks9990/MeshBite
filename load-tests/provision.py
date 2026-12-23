"""Prepare short-lived driver credentials in an isolated local database, outside HTTP throttling."""

import json

from app.auth import token
from app.database import db, sql, val

with db.begin() as c:
    pool = []
    for i in range(100):
        uid = val(
            c,
            "insert into users(email,name,role,password) values(%s,%s,'driver','disabled') on conflict(email) do update set active=true returning id",
            f"load{i}@mesh.test",
            f"Load driver {i}",
        )
        sql(c, "insert into drivers values(%s,22.552,88.353,true) on conflict do nothing", uid)
        pool.append(dict(id=uid, token=token(uid)))
    print(json.dumps(pool))
