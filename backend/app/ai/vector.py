import hashlib
import math
import re

# Interpretable synonym and word features. Same encoder at write and query time.
groups = [
    "spicy hot chilli fiery masala",
    "healthy light salad greens",
    "protein paneer dal tofu chickpea chicken egg",
    "sweet dessert cake chocolate ice",
    "breakfast dosa pancake",
    "rice biryani pulao",
    "italian pasta pizza",
    "vegan plant",
    "cold iced",
    "wrap roll burrito",
    "bowl ramen noodles",
]


def vector(s):
    x = [0.0] * 64
    for w in re.findall("[a-z]+", s.lower()):
        if w in [
            "for",
            "and",
            "a",
            "me",
            "the",
            "under",
            "find",
            "best",
            "some",
            "in",
            "with",
            "vegetarian",
            "veg",
            "meals",
            "food",
            "suggest",
            "show",
        ]:
            continue
        for i, g in enumerate(groups):
            if w in g.split():
                x[i] += 2
        x[12 + int(hashlib.sha256(w.encode()).hexdigest(), 16) % 52] += 1
    norm = math.sqrt(sum(i * i for i in x)) or 1
    return str([round(i / norm, 5) for i in x])
