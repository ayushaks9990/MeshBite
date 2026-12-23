from app.ai.vector import vector
from app.database import sql, val

# restaurant seed index, headline, price in rupees, vegetarian, searchable menu copy
SPECIALS = [
    (0, "Saffron Dum Biryani", 249, False, "Slow-cooked chicken, mint and fried onions"),
    (1, "Basil Margherita", 219, True, "Wood-fired pizza with mozzarella and tomato"),
    (2, "Double Crunch Burger", 229, False, "Two crispy chicken fillets, cheddar and smoky sauce"),
    (5, "Chilli Chicken Ramen", 259, False, "Spicy noodles, roast chicken and a jammy egg"),
    (3, "Paneer Butter Masala", 199, True, "Paneer in a rich tomato gravy with naan"),
    (6, "Midnight Brownie", 159, True, "Eggless chocolate brownie with vanilla ice cream"),
    (4, "Avocado Garden Bowl", 239, True, "Avocado, chickpeas and fresh garden greens"),
    (12, "Iced Caramel Latte", 149, True, "Cold espresso, milk and caramel over ice"),
    (8, "Chilli Garlic Spaghetti", 189, True, "Spicy pasta with garlic, broccoli and chilli flakes"),
    (9, "Chicken Tikka Wrap", 169, False, "Spicy chicken tikka roll with mint chutney"),
    (7, "Ghee Masala Dosa", 139, True, "Potato masala, sambar and coconut chutney"),
    (5, "Steamed Veg Momos", 129, True, "Vegetable dumplings with spicy red chutney"),
]


def add_specials(c, prefix="", offset=0):
    changed = set()
    for rank, (index, name, price, veg, tags) in enumerate(SPECIALS):
        rid = val(
            c,
            "select id from users where sample and role='restaurant' and email=%s",
            f"{prefix}restaurant{index}@mesh.test",
        )
        if not rid:
            continue
        mid = val(
            c,
            """insert into menu_items(restaurant,name,category,price,veg,tags,image,featured_rank)
            select id,%s,cuisine,%s,%s,%s,%s,%s from restaurants where id=%s
            on conflict(featured_rank) do nothing returning id""",
            name,
            price,
            veg,
            tags,
            f"pick{rank}",
            offset + rank,
            rid,
        )
        if mid:
            sql(c, "insert into menu_embeddings values (%s,%s)", mid, vector(name + " " + tags))
            changed.add(rid)
    return changed
