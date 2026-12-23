"""Read-only agents. Only the client can request changes via the normal checkout API."""

import re
from typing import Annotated

from app.ai import generate
from app.ai.vector import vector
from app.auth import check
from app.database import db, rows, val
from app.dispatch import distance
from app.redis import limit
from app.tracking import detail
from prometheus_client import Counter, Histogram
from pydantic import BaseModel, ConfigDict, Field

used = Counter("dm_assistant_turns", "Completed assistant turns", ["agent", "source"])
duration = Histogram("dm_assistant_seconds", "Time spent in a chat turn", ["agent"])


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=250)
    context: str = Field(default="", max_length=320)
    lat: float = Field(ge=-85, le=85)
    lng: float = Field(ge=-180, le=180)
    cart: dict[Annotated[int, Field(gt=0, le=2147483647)], Annotated[int, Field(ge=1, le=20)]] = (
        Field(default_factory=dict, max_length=30)
    )


def reply(message, **kwargs):
    return {
        "message": message,
        "items": [],
        "source": "Local",
        "quantity": 1,
        "context": "",
        **kwargs,
    }


class OrderAgent:
    name = "Order support"

    @staticmethod
    def run(user, t):
        match = re.search(r"(?:dm[- ]?|order\s*#?\s*|#)(\d{1,10})\b", t.message, re.I)
        if match:
            oid = int(match[1])
        else:
            with db.begin() as c:
                oid = val(
                    c, "select id from orders where customer=%s order by id desc limit 1", user["id"]
                )
        if not oid:
            return reply("You have no orders yet. Pick a dish to get started.")
        check(oid <= 2147483647, "Order unavailable", 404)
        o = detail(user, oid)
        progress = {
            "driver_offered": "A driver has 30 seconds to respond.",
            "preparing": "The kitchen is preparing your meal and dispatch is looking for a driver.",
            "confirmed": "The kitchen needs to accept the order.",
            "driver_assigned": "Your driver is waiting for the kitchen to finish.",
            "pending_payment": "The payment simulator has not confirmed your order yet.",
            "ready": "Waiting for pickup.",
            "out_for_delivery": "Follow your driver on the live map.",
        }
        text = f"DM-{oid} from {o['shop']} is {o['status'].replace('_', ' ')}."
        if re.search(r"payment|pay|charge|cost|refund|total|fee", t.message, re.I):
            text += f" Simulated payment of ₹{o['total']} including ₹{o['fee']} delivery · {o['payment']}."
        else:
            text += " " + (o["reason"] or progress.get(o["status"], ""))
        return reply(text.strip(), order_id=oid)


class SavingsAgent:
    name = "Cart savings"

    @staticmethod
    def run(user, t):
        if not t.cart:
            return reply(
                "Add something to your cart first. I can compare prices within the same kitchen."
            )
        with db.begin() as c:
            selected = rows(
                c,
                "select id,restaurant,category,price,veg,name from menu_items where id=any(%s) and available",
                list(t.cart),
            )
            check(
                len(selected) == len(t.cart) and len({m["restaurant"] for m in selected}) == 1,
                "Please refresh this cart.",
                409,
            )
            options = rows(
                c,
                """select m.id,m.restaurant,m.category,m.price,m.name,m.veg,r.name shop,
            case when left(m.image,5)='data:' then 'upload-'||m.id else m.image end image
            from menu_items m join restaurants r on r.id=m.restaurant
            join users u on u.id=r.id where m.restaurant=%s and m.available and u.active and r.opened order by m.price,m.id""",
                selected[0]["restaurant"],
            )
        swaps = [
            ((a["price"] - b["price"]) * t.cart[a["id"]], a, b)
            for a in selected
            for b in options
            if a["category"] == b["category"]
            and a["veg"] == b["veg"]
            and a["price"] > b["price"]
            and b["id"] not in t.cart
        ]
        if not swaps:
            return reply(
                "I couldn't find a cheaper option in the same category and dietary group at this kitchen."
            )
        amount, a, b = max(swaps, key=lambda row: row[0])
        n = t.cart[a["id"]]
        return reply(
            f"Swap {n} × {a['name']} for {n} × {b['name']} to save ₹{amount} on food. Portions can differ. Your cart is unchanged.",
            items=[b],
            quantity=n,
            replace_id=a["id"],
        )


BUDGET = r"(?:under|below|within|up to|budget(?: of)?|less than|max|₹|rs\.?)\s*₹?\s*(\d{1,6})"


# Generated text is confined to a preference question. The database supplies all facts.
QUESTION_WORDS = set(
    "would do want prefer should shall looking which how is are can you i me us we like for "
    "a an the to or with in and something these some my your that more less even cheaper "
    "faster quickest cheapest quick affordable budget friendly lower price prices "
    "delivery options dishes meals picks sort show see by first focus on important value "
    "matters cost speed savings save money time instead find recommend suggest prioritize".split()
)


class MenuAgent:
    name = "Menu guide"

    @staticmethod
    def run(user, t):
        query = t.message.lower()
        previous = t.context.lower()
        if previous and re.search(
            r"^(?:and |make |only |cheaper|faster|instead|under|below|for |what about|show me cheaper|more like|same |veg only|spicier)",
            query,
        ):
            query = previous + " " + query
        query = query[-320:]
        if re.search(r"\b(allerg\w*|gluten|nut[- ]free|calories|lactose)\b", query):
            return reply(
                "I can show menu tags, but the kitchens have not verified allergens or nutrition. Please confirm with the restaurant before ordering."
            )
        budget = re.findall(BUDGET, query)
        numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
        sizes = re.findall(r"\bfor (one|two|three|four|five|six|[1-9])\b", query)
        n = int(numbers.get(sizes[-1], sizes[-1])) if sizes else 1
        cap = int(budget[-1]) if budget else None
        diets = re.findall(r"\b(non[- ]?veg(?:etarian)?|veg(?:etarian)?)\b", query)
        veg = not diets[-1].startswith("non") if diets else None
        words = re.findall(
            r"\b(?:spicy|chicken|paneer|protein|vegan|tofu|egg|biryani|pizza|burger|pasta|dosa|ramen|momos|brownie|coffee|salad|dessert|noodles|wrap|cake)s?\b",
            query,
        )
        mandatory = {
            w[:-1]
            if w in ["burgers", "pizzas", "desserts", "cakes", "wraps", "salads", "brownies"]
            else w
            for w in words
        }
        avoid = set(
            re.findall(
                r"\b(?:without|no|avoid|exclude) (chicken|egg|paneer|tofu|meat|spicy)\b", query
            )
        )
        mandatory -= avoid
        if "meat" in avoid:
            veg = True
        if "not spicy" in query or "mild" in query:
            mandatory.discard("spicy")
        with db.begin() as c:
            if not any(
                distance(t.model_dump(), z) <= z["radius"]
                for z in rows(c, "select * from delivery_zones")
            ):
                return reply("This pin is outside the delivery zones. Select a service area in Delivery location.")
            candidates = rows(
                c,
                """select m.id,m.name,m.restaurant,m.price,m.tags,m.veg,m.category,m.featured_rank,
            case when left(m.image,5)='data:' then 'upload-'||m.id else m.image end image,
            r.name shop,r.lat,r.lng,r.prep,(e.embedding <-> %s::vector) -
            case when exists(select 1 from order_items i join orders o on o.id=i.order_id where o.status='delivered' and o.customer=%s and i.item=m.id) then .2 else 0 end score
            from menu_items m join menu_embeddings e on e.item=m.id join restaurants r on m.restaurant=r.id join users u on u.id=r.id
            where m.available and r.opened and u.active and m.price<=%s order by score,m.id""",
                vector(query),
                user["id"],
                cap // n if cap is not None else 50000,
            )
        matches = []
        for d in candidates:
            text = " ".join([d["name"], d["category"], d["tags"]]).lower()
            if veg is not None and veg != d["veg"]:
                continue
            if any(not re.search(r"\b" + w + r"s?\b", text) for w in mandatory):
                continue
            if any(re.search(r"\b" + w + r"s?\b", text) for w in avoid):
                continue
            if ("not spicy" in query or "mild" in query or "spicy" in avoid) and re.search(
                "spicy|chilli", text
            ):
                continue
            km = distance(t.model_dump(), d)
            if km > 12:
                continue
            d["eta"] = d["prep"] + round(3 * km) + 4
            for field in ("lat", "lng", "prep"):
                d.pop(field)
            matches.append(d)
        if not matches:
            return reply(
                "I couldn't find an available match nearby. Try a different dish or a higher budget.",
                context=query,
            )
        # Model can rank known records only. Explicit sorts take precedence.
        fastest = bool(re.search("fast|quick|soon", t.message, re.I))
        cheapest = bool(re.search("cheap|lowest|least expensive", t.message, re.I))
        result = {}
        if fastest or cheapest:
            matches.sort(key=lambda d: d["eta" if fastest else "price"])
        else:
            matches.sort(key=lambda d: d["score"] - (0.15 if d["featured_rank"] is not None else 0))
            candidates = matches[:16]
            result = generate(
                user["id"],
                'You are Miso, a local menu guide. Rerank the dishes for the request. Return JSON {"ids":[three integer menu IDs],"question":"a short conversational follow-up question asking whether the user prefers faster delivery or cheaper options"}. Use only plain words in the question. No numbers or factual claims. Never invent IDs.',
                dict(
                    query=query,
                    menu=[
                        {k: i[k] for k in ("id", "name", "price", "veg", "tags")} for i in candidates
                    ],
                ),
            )
        available = {d["id"] for d in matches[:16]}
        raw = result.get("ids")
        ids = [i for i in raw if type(i) is int and i in available] if isinstance(raw, list) else []
        if ids:
            matches.sort(key=lambda d: ids.index(d["id"]) if d["id"] in ids else 100)
        # Prefer different dishes over multiple sizes of the same item.
        unique = {}
        for d in matches:
            unique.setdefault(d["name"].split(" · ")[0].lower(), d)
        picks = list(unique.values())[:3]
        intro = (
            "Fastest estimates first."
            if fastest
            else "Lowest prices first."
            if cheapest
            else "Here’s what I found nearby."
        )
        if cap is not None:
            intro += f" Each option fits ₹{cap} for {n}, before delivery."
        elif n > 1:
            intro += f" Each option includes {n} servings."
        question = result.get("question")
        if (
            ids
            and isinstance(question, str)
            and re.fullmatch(
                r"(?:would|do|want|prefer|should|shall|looking|which|how|is|are|can)[ a-z,]{4,90}[?]",
                question,
                re.I,
            )
            and set(re.findall("[a-z]+", question.lower())) <= QUESTION_WORDS
        ):
            intro += " " + question
        return reply(intro, items=picks, source="Groq" if ids else "Local", quantity=n, context=query)


def respond(user, turn):
    check(user["role"] == "customer")
    check(
        limit("assistant:" + str(user["id"]), 30) != 0, "Please pause a moment between requests.", 429
    )
    text = turn.message.lower()
    if re.search(
        r"\b(cancel|refund my|place (?:my |an )?order|delete|pay now|change my order)\b", text
    ):
        return reply(
            "I can check an order or suggest meals. Use Orders or Cart to confirm changes.",
            agent="Miso",
        )
    if re.search(
        r"\b(?:track|order status|my order|my delivery|driver|payment|refund|where is|when will|dm[- ]?\d+|order\s*#?\d+|eta|delayed)\b",
        text,
    ):
        agent = OrderAgent
    elif re.search(r"\b(?:cart|swap|save money|save on)\b", text):
        agent = SavingsAgent
    elif text.strip("!?. ") in ("hi", "hey", "hello", "help", "thanks", "thank you"):
        return reply(
            "I can find meals, suggest a cheaper swap, or check your latest order. Try “spicy chicken under ₹250”.",
            agent="Miso",
        )
    else:
        agent = MenuAgent
    with duration.labels(agent.name).time():
        result = agent.run(user, turn)
    used.labels(agent.name, result["source"]).inc()
    return dict(agent=agent.name, **result)
