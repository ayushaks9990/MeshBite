import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  ArrowLeft,
  Clock3,
  Heart,
  Leaf,
  Star,
  Plus,
  ChevronRight,
  X,
} from "lucide-react";
import { api, img, money, type Row } from "../common";
const categories = [
  "Biryani",
  "Pizza",
  "Burgers",
  "Asian",
  "Indian",
  "South Indian",
  "Desserts",
  "Cafe",
  "Rolls",
  "Bowls",
  "Pasta",
  "Snacks",
];

type Props = {
  shops: Row[];
  dishes: Row[];
  open: (s: Row) => void;
  faves: boolean;
  cart: Row;
  change: (s: Row, i: Row, n: number) => void;
  query: string;
  clear: () => void;
};
export default function Discover({
  shops,
  dishes,
  open,
  faves,
  cart,
  change,
  query,
  clear,
}: Props) {
  const [cat, C] = useState(""),
    [veg, V] = useState(false),
    [quick, T] = useState(false),
    [sort, S] = useState("Recommended"),
    [wish, W] = useState<number[]>(JSON.parse(localStorage.dmFav || "[]")),
    [limit, show] = useState(4);
  const slider = useRef<HTMLDivElement>(null),
    list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    C("");
    show(query ? 12 : 4);
  }, [query]);
  const q = query.trim().toLowerCase();
  const byId = new Map(shops.map((s) => [s.id, s]));
  const filtered = !!(q || cat);
  const visible = dishes.filter(
    (d) =>
      byId.has(d.restaurant) &&
      (!cat || d.category === cat) &&
      (filtered
        ? [d.name, d.category, d.tags, d.shop]
            .join(" ")
            .toLowerCase()
            .includes(q)
        : d.featured_rank != null),
  );
  const matchedShops = new Set(
    filtered ? visible.map((d) => d.restaurant) : [],
  );
  const matching = shops.filter(
    (s) =>
      (!faves || wish.includes(s.id)) &&
      (!cat || s.cuisine === cat) &&
      (!veg || s.veg) &&
      (!quick || s.eta < 30) &&
      ([s.name, s.cuisine, s.dishes].join(" ").toLowerCase().includes(q) ||
        matchedShops.has(s.id)),
  );
  if (sort === "Rating") matching.sort((a, b) => b.rating - a.rating);
  if (sort === "Nearest") matching.sort((a, b) => a.km - b.km);
  if (sort === "Fastest") matching.sort((a, b) => a.eta - b.eta);
  const hero = dishes.find(
    (d) =>
      d.featured_rank === 1 &&
      d.image === "pick1" &&
      d.name === "Basil Margherita" &&
      byId.has(d.restaurant),
  );
  const outlet = hero && byId.get(hero.restaurant);
  if (!filtered)
    visible.sort((a, b) => Number(a === hero) - Number(b === hero));
  function controls(d: Row, banner = false) {
    const set = (n: number) => change(byId.get(d.restaurant)!, d, n);
    return cart[d.id] ? (
      <Qty n={cart[d.id].qty} set={set} />
    ) : (
      <button
        className={banner ? "heroAdd" : "quickAdd"}
        aria-label={"Add " + d.name + " to cart"}
        onClick={() => set(1)}
      >
        {banner ? (
          <>
            <Plus /> Add to cart <span>{money(d.price)}</span>
          </>
        ) : (
          <Plus />
        )}
      </button>
    );
  }
  return (
    <>
      {!faves && !q && (
        <>
          {hero && outlet && (
            <section className="editorial">
              <div className="story">
                <div className="kicker">
                  Featured kitchen <span /> {outlet.name}
                </div>
                <h1>{hero.name}</h1>
                <p>{hero.tags}</p>
                <div className="detailsRow">
                  {!!outlet.rating && (
                    <>
                      <Star fill="currentColor" />
                      {outlet.rating.toFixed(1)}
                      <i />
                    </>
                  )}
                  <Clock3 />
                  {outlet.eta} min
                  <i />
                  {outlet.km} km
                </div>
                <div className="row">
                  {controls(hero, true)}
                  <button className="kitchen" onClick={() => open(outlet)}>
                    View menu <ChevronRight />
                  </button>
                </div>
              </div>
            </section>
          )}
          <section className="cravings section">
            <div className="between">
              <h2>Browse by cuisine</h2>
              <div className="row">
                {[-1, 1].map((n) => (
                  <button
                    key={n}
                    aria-label={
                      n === 1 ? "More categories" : "Previous categories"
                    }
                    className="circle"
                    onClick={() =>
                      slider.current?.scrollBy({
                        left: n * slider.current.clientWidth * 0.75,
                        behavior: "smooth",
                      })
                    }
                  >
                    {n < 0 ? <ArrowLeft /> : <ArrowRight />}
                  </button>
                ))}
              </div>
            </div>
            <div className="categories" ref={slider}>
              {categories.map((title, i) => (
                <button
                  key={title}
                  aria-pressed={cat === title}
                  onClick={() => {
                    C(cat === title ? "" : title);
                    show(cat === title ? 4 : 12);
                    document
                      .getElementById("picks")
                      ?.scrollIntoView({ block: "start", behavior: "smooth" });
                  }}
                >
                  <span
                    style={{
                      backgroundPosition:
                        ((i % 4) * 100) / 3 +
                        "% " +
                        Math.floor(i / 4) * 50 +
                        "%",
                    }}
                  />
                  {title}
                </button>
              ))}
            </div>
          </section>
        </>
      )}
      {!faves && (
        <section id="picks" className="section picks">
          <div className="between">
            <h2>
              {q ? "Search results" : cat ? cat + " picks" : "Popular dishes"}
            </h2>
            {filtered ? (
              <button
                className="more"
                onClick={() => {
                  C("");
                  clear();
                  show(4);
                  window.scrollTo(0, 0);
                }}
              >
                Clear <X />
              </button>
            ) : (
              visible.length > 4 && (
                <button
                  className="more"
                  onClick={() => show(limit === 4 ? visible.length : 4)}
                >
                  {limit === 4 ? "See all" : "Show less"} <ArrowRight />
                </button>
              )
            )}
          </div>
          {!visible.length ? (
            <p>
              {dishes.length
                ? "No matching dishes at open kitchens."
                : "No dishes available here right now."}
            </p>
          ) : (
            <div className="gridCards">
              {visible.slice(0, limit).map((d) => {
                const shop = byId.get(d.restaurant)!;
                return (
                  <article key={d.id} className="dish">
                    <button
                      className="view"
                      onClick={() => open(shop)}
                      aria-label={"Open " + d.shop + " menu"}
                    >
                      <div className="photo">
                        <img src={img(d.image)} alt={d.name} loading="lazy" />
                        <i
                          className={d.veg ? "veg" : ""}
                          title={d.veg ? "Vegetarian" : "Non-veg"}
                        />
                      </div>
                      <div className="between">
                        <h3>{d.name}</h3>
                        <strong>{money(d.price)}</strong>
                      </div>
                      <p>
                        {d.shop} <span>·</span> {shop.eta} min
                      </p>
                    </button>
                    <div className="action">{controls(d)}</div>
                  </article>
                );
              })}
            </div>
          )}
          {filtered && visible.length > limit && (
            <button className="pill reveal" onClick={() => show(limit + 12)}>
              More dishes <Plus />
            </button>
          )}
        </section>
      )}
      <section className="section restaurants" ref={list}>
        <div className="between wrap">
          <h2>
            {faves ? "Saved restaurants" : cat || "Restaurants near you"}{" "}
            <small>{matching.length}</small>
          </h2>
          <div className="row wrap">
            <button
              className={"pill " + (veg ? "on" : "")}
              onClick={() => V(!veg)}
            >
              <Leaf color="#09845d" />
              Veg options
            </button>
            <button
              className={"pill " + (quick ? "on" : "")}
              onClick={() => T(!quick)}
            >
              <Clock3 />
              Under 30 min
            </button>
            <select
              aria-label="Sort restaurants"
              className="pill"
              onChange={(e) => S(e.target.value)}
            >
              {["Recommended", "Nearest", "Rating", "Fastest"].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="gridCards">
          {matching.map((s) => (
            <article key={s.id} className="shop">
              <button onClick={() => open(s)} className="view">
                <div className="photo">
                  <img loading="lazy" src={img(s.image)} alt={s.cuisine} />
                  <span>
                    <Clock3 />
                    {s.opened ? s.eta + " min" : "Closed"}
                  </span>
                </div>
                <div className="between">
                  <h3>{s.name}</h3>
                  <strong className="rating">
                    <Star fill="currentColor" />
                    {s.rating ? s.rating.toFixed(1) : "New"}
                  </strong>
                </div>
                <p>
                  {s.cuisine} · {s.km} km{" "}
                  {s.minimum ? " · From " + money(s.minimum) : ""}
                </p>
              </button>
              <button
                aria-label={"Save " + s.name}
                className="heart circle"
                onClick={() => {
                  const arr = wish.includes(s.id)
                    ? wish.filter((x) => x !== s.id)
                    : [...wish, s.id];
                  W(arr);
                  localStorage.dmFav = JSON.stringify(arr);
                }}
              >
                <Heart fill={wish.includes(s.id) ? "#185b43" : "none"} />
              </button>
            </article>
          ))}
        </div>
        {!matching.length && (
          <p>
            {faves
              ? "Save a restaurant using its heart button."
              : "No matches here. Try another dish or clear your filters."}
          </p>
        )}
      </section>
    </>
  );
}
export function Menu({
  shop,
  change,
  cart,
}: {
  shop: Row;
  change: (s: Row, i: Row, n: number) => void;
  cart: Row;
}) {
  const [items, I] = useState<Row[]>([]),
    [reviews, R] = useState<Row[]>([]),
    [veg, V] = useState(false);
  useEffect(() => {
    api("menu/" + shop.id).then(I);
    api("reviews/" + shop.id).then(R);
  }, [shop.id]);
  return (
    <>
      <p>
        {shop.cuisine} · {shop.km} km ·{" "}
        {shop.sample ? "Sample restaurant" : "Manual fulfilment"}
      </p>
      <div className="between">
        <b>{shop.opened ? "Menu" : "Closed"}</b>
        <button className={"pill " + (veg ? "on" : "")} onClick={() => V(!veg)}>
          Veg only
        </button>
      </div>
      {items
        .filter((i) => !veg || i.veg)
        .map((i) => (
          <div className="line" key={i.id}>
            <img src={img(i.image)} alt={i.name} />
            <div className="grow">
              <b>{i.name}</b>
              <p>
                {money(i.price)} · {i.veg ? "Veg" : "Non-veg"}
              </p>
              <small>{i.tags}</small>
            </div>
            {cart[i.id] ? (
              <Qty n={cart[i.id].qty} set={(n) => change(shop, i, n)} />
            ) : (
              <button
                className="outline"
                disabled={!i.available || !shop.opened}
                onClick={() => change(shop, i, 1)}
              >
                {i.available ? "Add +" : "Sold out"}
              </button>
            )}
          </div>
        ))}
      <details>
        <summary>Reviews ({reviews.length})</summary>
        {reviews.map((r, i) => (
          <p key={i}>
            ★ {r.rating} · {r.comment}
          </p>
        ))}
      </details>
    </>
  );
}
export function Qty({ n, set }: { n: number; set: (n: number) => void }) {
  return (
    <div className="qty">
      <button aria-label="Decrease quantity" onClick={() => set(n - 1)}>
        −
      </button>
      {n}
      <button
        aria-label="Increase quantity"
        disabled={n >= 20}
        onClick={() => set(n + 1)}
      >
        +
      </button>
    </div>
  );
}
