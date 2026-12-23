from app.ai.vector import vector
from app.database import db, rows, sql, val
from app.redis import call, get, put


def menu(rid):
    key = f"menu:{rid}"
    saved = get(key)
    if saved is not None:
        return saved
    with db.begin() as c:
        result = rows(
            c,
            "select * from menu_items where restaurant=%s order by featured_rank nulls last,id",
            rid,
        )
    put(key, result, 120)
    return result


def save(c, rid, b):
    args = (b.name, b.category, b.price, b.veg, b.tags, b.image, b.available)
    sql(c, "insert into food_categories values(%s) on conflict do nothing", b.category)
    if b.id:
        mid = val(
            c,
            "update menu_items set name=%s,category=%s,price=%s,veg=%s,tags=%s,image=%s,available=%s where id=%s and restaurant=%s returning id",
            *args,
            b.id,
            rid,
        )
    else:
        mid = val(
            c,
            "insert into menu_items(name,category,price,veg,tags,image,available,restaurant) values(%s,%s,%s,%s,%s,%s,%s,%s) returning id",
            *args,
            rid,
        )
    if mid:
        sql(
            c,
            "insert into menu_embeddings values(%s,%s) on conflict(item) do update set embedding=excluded.embedding",
            mid,
            vector(" ".join([b.name, b.category, b.tags])),
        )
    return mid


def invalidate(rid):
    call("delete", f"menu:{rid}", f"restaurant:{rid}", "catalog")
    call("incr", "catalog:version")


def dishes():
    """Cache small menu cards. User-uploaded images are served on demand."""
    key = "dishes:" + str(call("get", "catalog:version") or 0)
    saved = get(key)
    if saved is not None:
        return saved
    with db.begin() as c:
        cards = rows(
            c,
            """select m.id,m.restaurant,m.category,m.name,m.veg,m.price,m.tags,mod(m.featured_rank,100) featured_rank,
          case when left(m.image,5)='data:' then 'upload-'||m.id else m.image end as image,
          r.name shop from menu_items m join restaurants r on r.id=m.restaurant
          join users u on u.id=r.id where r.opened and u.active and m.available
          order by m.featured_rank nulls last,m.id""",
        )
    put(key, cards, 45)
    return cards
