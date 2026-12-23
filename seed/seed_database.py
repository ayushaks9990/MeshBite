import os
import random
import time
from types import SimpleNamespace

from app.ai.vector import vector
from app.auth import hashed
from app.customers import create
from app.database import db, rows, sql, val
from app.menu import invalidate
from app.redis import geo

from seed.specials import add_specials

shops = [
    (
        "Dum & Saffron",
        "Biryani",
        "rice",
        "Hyderabadi chicken|Paneer dum|Kolkata egg|Lucknowi chicken|Royal veg",
    ),
    (
        "Crust Society",
        "Pizza",
        "pizza2",
        "Margherita|Pepperoni|Garden pesto|Spicy chicken|Four cheese",
    ),
    (
        "Stack House",
        "Burgers",
        "burger",
        "Smoky chicken|Double cheese|Crispy potato|Grilled paneer|BBQ chicken",
    ),
    (
        "The Curry Leaf",
        "Indian",
        "curry",
        "Butter chicken|Paneer tikka|Dal makhani|Chicken masala|Palak paneer",
    ),
    (
        "Green Table",
        "Bowls",
        "bowl",
        "Chickpea salad|Tofu greens|Roasted corn|Paneer protein|Avocado",
    ),
    (
        "Wok Street",
        "Asian",
        "noodles",
        "Spicy chicken ramen|Tofu ramen|Sesame noodles|Chilli egg noodles|Garlic noodles",
    ),
    (
        "Cocoa & Co.",
        "Desserts",
        "cake",
        "Chocolate cake|Truffle cake|Vanilla cake|Caramel cake|Mocha cake",
    ),
    (
        "Morning Filter",
        "South Indian",
        "dosa",
        "Masala dosa|Plain dosa|Podi idli|Onion uttapam|Ghee dosa",
    ),
    (
        "Pasta Lane",
        "Pasta",
        "pasta",
        "Basil pesto|Tomato penne|Chicken alfredo|Mushroom penne|Garlic fusilli",
    ),
    ("Kathi Club", "Rolls", "roll", "Egg|Chicken|Paneer|Spicy potato|Double egg"),
    ("Miso Room", "Asian", "sushi", "Avocado maki|Salmon sushi|Tofu maki|Cucumber maki|Prawn roll"),
    (
        "Old Town Kitchen",
        "Indian",
        "indian",
        "Kadai chicken|Chana masala|Paneer bhurji|Dal tadka|Chicken korma",
    ),
    ("Bean District", "Cafe", "coffee", "Latte|Cappuccino|Mocha|Flat white|Americano"),
    (
        "Firestone",
        "Pizza",
        "pizza",
        "Tomato basil|Garlic corn|Spicy chicken|Olive pesto|Paneer tikka",
    ),
    (
        "Bun Theory",
        "Burgers",
        "burger2",
        "Chicken melt|Potato smash|Paneer crunch|Chilli chicken|Cheese melt",
    ),
    (
        "Garden Club",
        "Bowls",
        "salad",
        "Garden salad|Corn salad|Quinoa salad|Chickpea salad|Tofu salad",
    ),
    (
        "Chai Stop",
        "Snacks",
        "naan",
        "Potato samosa|Paneer samosa|Peas samosa|Corn samosa|Chilli samosa",
    ),
    (
        "Scoop Studio",
        "Desserts",
        "ice",
        "Dark chocolate sundae|Vanilla sundae|Mango sundae|Mocha sundae|Oreo sundae",
    ),
    (
        "Brunch Room",
        "Cafe",
        "pancake",
        "Maple pancakes|Honey pancakes|Berry pancakes|Banana pancakes|Cocoa pancakes",
    ),
    ("Lime & Chilli", "Rolls", "taco", "Chicken taco|Bean taco|Mushroom taco|Tofu taco|Fish taco"),
]


def build_menu(c, add):
    menu = []
    for i, (name, category, image, dishes) in enumerate(shops):
        shop = add("restaurant", i, name)
        sql(c, "insert into food_categories values(%s) on conflict do nothing", category)
        sql(
            c,
            "update restaurants set cuisine=%s,image=%s,prep=%s where id=%s",
            category,
            image,
            10 + i * 3 % 18,
            shop,
        )
        for k in range(10):
            suffix = {
                "Biryani": " biryani",
                "Pizza": " pizza",
                "Burgers": " burger",
                "Bowls": " bowl",
                "Rolls": " roll" if image == "roll" else "",
            }.get(category, "")
            dish = dishes.split("|")[k % 5] + suffix + (" · large" if k >= 5 else "")
            veg = not any(
                w in dish.lower() for w in ["chicken", "egg", "pepperoni", "salmon", "fish", "prawn"]
            )
            tags = (
                "high protein "
                if any(w in dish.lower() for w in ["chicken", "tofu", "paneer", "chickpea"])
                else ""
            ) + ("spicy" if k % 5 == 3 else "classic")
            price = 99 + ((3 * i + k % 5 * 2) % 14) * 10 + (70 if k >= 5 else 0)
            mid = val(
                c,
                "insert into menu_items(restaurant,name,category,price,veg,tags,image) values(%s,%s,%s,%s,%s,%s,%s) returning id",
                shop,
                dish,
                category,
                price,
                veg,
                tags,
                image,
            )
            sql(
                c,
                "insert into menu_embeddings values(%s,%s)",
                mid,
                vector(" ".join([dish, category, tags])),
            )
            menu.append((shop, mid, dish, price))
    return menu


# Stable identifiers keep the existing catalogue and order history intact on upgrade.
MARKETS = [
    ("blr", "Indiranagar, Bengaluru", 12.9784, 77.6408),
    ("bom", "Bandra West, Mumbai", 19.0607, 72.8362),
    ("del", "Connaught Place, Delhi", 28.6315, 77.2167),
    ("hyd", "Banjara Hills, Hyderabad", 17.4138, 78.4398),
]


def seed_market(c, code, address, lat, lng, offset):
    if not val(
        c, "insert into seed_sets(name) values (%s) on conflict do nothing returning name", code
    ):
        return set()
    rng = random.Random(code)
    sql(c, "insert into delivery_zones(name,lat,lng,radius) values (%s,%s,%s,9)", address, lat, lng)

    def add(role, i, name):
        return create(
            c,
            SimpleNamespace(
                name=name,
                email=f"{code}-{role}{i}@mesh.test",
                role=role,
                password="",
                lat=lat + rng.uniform(-0.022, 0.022),
                lng=lng + rng.uniform(-0.022, 0.022),
                address=address,
                cuisine="",
            ),
            True,
        )

    for i in range(12):
        add("driver", i, f"{code.upper()} Courier {i + 1}")
    build_menu(c, add)
    return add_specials(c, code + "-", offset)


def seed():
    rng = random.Random(12)
    now = time.time()
    with db.begin() as c:
        sql(c, "select pg_advisory_xact_lock(963101)")
        if os.getenv("ADMIN_PASSWORD"):
            sql(
                c,
                "insert into users(email,name,password,role) values('admin@mesh.test','Operations',%s,'admin') on conflict(email) do update set password=excluded.password where users.role='admin'",
                hashed(os.environ["ADMIN_PASSWORD"]),
            )
        if not val(c, "select count(*) from delivery_zones"):
            for name, lat, lng in [
                ("Park Street", 22.552, 88.353),
                ("Salt Lake", 22.583, 88.414),
                ("Howrah", 22.59, 88.32),
                ("Ballygunge", 22.527, 88.365),
                ("New Town", 22.58, 88.46),
            ]:
                sql(
                    c,
                    "insert into delivery_zones(name,lat,lng,radius) values(%s,%s,%s,8)",
                    name,
                    lat,
                    lng,
                )

            def add(role, i, name):
                return create(
                    c,
                    SimpleNamespace(
                        name=name,
                        email=f"{role}{i}@mesh.test",
                        role=role,
                        password="",
                        lat=22.552 + rng.uniform(-0.03, 0.03),
                        lng=88.353 + rng.uniform(-0.03, 0.03),
                        address=f"{i + 1} Sample Lane, Kolkata",
                        cuisine="",
                    ),
                    True,
                )

            people = [
                "Mira",
                "Arjun",
                "Ishani",
                "Dev",
                "Kabir",
                "Riya",
                "Ananya",
                "Neel",
                "Tara",
                "Vikram",
            ]
            customers = [add("customer", i, people[i % 10] + f" C{i + 1}") for i in range(30)]
            drivers = [add("driver", i, people[i % 10] + f" D{i + 1}") for i in range(40)]
            for uid in customers[:20]:
                sql(
                    c,
                    "insert into addresses(customer,address,lat,lng) values(%s,'Park Street, Kolkata',22.552,88.353)",
                    uid,
                )
            menu = build_menu(c, add)
            for i in range(505):
                shop, mid, dish, price = menu[(i * 37) % 200]
                active = i >= 500
                ts = now - (505 - i) * 3600
                driver = drivers[i % 40]
                oid = val(
                    c,
                    """insert into orders(customer,restaurant,driver,status,created,updated,due,total,fee,eta,lat,lng,address,mode,auto,ikey)
                values(%s,%s,%s,%s,%s,%s,%s,%s,30,25,22.552,88.353,'Park Street, Kolkata','success',true,%s) returning id""",
                    customers[i % 30],
                    shop,
                    driver,
                    "out_for_delivery" if active else "delivered",
                    ts,
                    now if active else ts + 1400,
                    now + 5 if active else None,
                    price + 30,
                    "sample-" + str(i),
                )
                sql(c, "insert into order_items values(%s,%s,%s,%s,1)", oid, mid, dish, price)
                sql(c, "insert into payments values(%s,'paid',%s)", oid, price + 30)
                sql(
                    c,
                    "insert into driver_assignments(order_id,driver,status,started) values(%s,%s,%s,%s)",
                    oid,
                    driver,
                    "active" if active else "done",
                    ts,
                )
                if i < 300:
                    sql(
                        c,
                        "insert into reviews values(%s,%s,%s,%s)",
                        oid,
                        shop,
                        rng.choice([4, 5, 5, 5, 4, 3]),
                        rng.choice(
                            [
                                "Great flavour, well packed.",
                                "Arrived a little late.",
                                "Would order this again.",
                                "Good portions.",
                                "Could be served warmer.",
                            ]
                        ),
                    )
        updated = add_specials(c)
        for index, market in enumerate(MARKETS, 1):
            updated |= seed_market(c, *market, offset=100 * index)
        for kind in ("restaurants", "drivers"):
            for r in rows(c, "select id,lat,lng from " + kind):
                geo(kind, **r)
    if updated:
        # One version bump invalidates both aggregate caches after the transaction.
        from app.redis import call

        call("delete", *(f"menu:{rid}" for rid in updated))
        invalidate(next(iter(updated)))


if __name__ == "__main__":
    seed()
