import { lazy, Suspense, useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Bell,
  ChevronDown,
  Heart,
  MapPin,
  ReceiptText,
  ShoppingBag,
  User,
  Compass,
  Search,
  X,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "@fontsource-variable/dm-sans";
import "leaflet/dist/leaflet.css";
import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/fraunces";
import { useCatalogue } from "./customer/useCatalogue";
import "./style.css";
import "./storefront.css";
import Miso from "./customer/Miso";
import {
  Account,
  api,
  home,
  img,
  Location,
  Modal,
  money,
  notice,
  point,
  type Point,
  type Row,
} from "./common";
import Discover, { Menu, Qty } from "./customer/Discover";
import { Tracking, Orders } from "./components/Orders";
import Driver from "./driver/Driver";
import Manage from "./restaurant/Manage";
const Admin = lazy(() => import("./admin/Dashboard"));
const Stats = lazy(() =>
  import("./admin/Dashboard").then((m) => ({ default: m.Stats })),
);
function App() {
  const [query, setQuery] = useState(""),
    [identity, resetChat] = useState(0),
    [me, U] = useState<Row>(),
    [page, G] = useState("Explore"),
    [modal, M] = useState(""),
    [shop, H] = useState<Row>(),
    [oid, O] = useState(0),
    [p, P] = useState<Point>(home),
    [loc, L] = useState<Point>(home),
    [cart, C] = useState<Row>({}),
    [mode, A] = useState("success"),
    [quote, Q] = useState<Row>(),
    [toast, N] = useState(""),
    [busy, B] = useState(false),
    [ready, R] = useState(false);
  const key = useRef(crypto.randomUUID()),
    guest = useRef<Promise<Row> | null>(null);
  const role = me?.role || "customer",
    customer = role === "customer",
    rows = Object.values(cart) as Row[],
    count = rows.reduce((n, i) => n + i.qty, 0);
  const {
    shops,
    dishes,
    loading,
    failure,
    reload: load,
  } = useCatalogue(loc, customer);
  const refresh = async () => {
    if (localStorage.dmToken) U(await api("me"));
    load();
  };
  async function session(d?: Row) {
    if (d) localStorage.dmToken = d.token;
    const u = await api("me");
    U(u);
    if (u.addresses?.length) L(point(u.addresses[0]));
    else if (u.profile?.lat != null) L(point(u.profile));
    if (u.role === "customer") {
      const saved =
        (await api("cart")) ||
        JSON.parse(localStorage["cart" + u.id] || "null");
      if (saved) {
        const items: Row[] = await api("menu/" + saved.restaurant);
        C(
          Object.fromEntries(
            items
              .filter((i) => saved.items[i.id])
              .map((i) => [i.id, { ...i, qty: saved.items[i.id] }]),
          ),
        );
      }
    }
    return u;
  }
  async function ensure() {
    if (me) return me;
    if (!guest.current)
      guest.current = api("demo", "POST")
        .then(session)
        .finally(() => (guest.current = null));
    return guest.current;
  }
  useEffect(() => {
    const show = (e: any) => N(e.detail),
      fail = (e: PromiseRejectionEvent) => {
        e.preventDefault();
        N(e.reason?.message || "Please try again");
      };
    window.addEventListener("notice", show);
    window.addEventListener("unhandledrejection", fail);
    if (localStorage.dmToken)
      session()
        .catch((e) => {
          if (/sign in|Account unavailable/i.test(e.message))
            delete localStorage.dmToken;
          N(e.message);
        })
        .finally(() => R(true));
    else R(true);
    return () => {
      window.removeEventListener("notice", show);
      window.removeEventListener("unhandledrejection", fail);
    };
  }, []);

  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => N(""), 4600);
      return () => clearTimeout(t);
    }
  }, [toast]);
  const checkoutShop = shops.find((s) => s.id === rows[0]?.restaurant);
  const payload = {
    ...loc,
    restaurant: rows[0]?.restaurant,
    items: Object.fromEntries(rows.map((i) => [i.id, i.qty])),
    auto: !!checkoutShop?.sample,
    mode,
  };
  useEffect(() => {
    if (!ready || !me || !customer) return;
    const saved = count
      ? { restaurant: payload.restaurant, items: payload.items }
      : null;
    localStorage["cart" + me.id] = JSON.stringify(saved);
    const t = setTimeout(() => api("cart", "PUT", saved), 180);
    return () => clearTimeout(t);
  }, [cart, me?.id, ready]);
  useEffect(() => {
    Q(undefined);
    if (modal === "Cart" && count && checkoutShop) {
      let active = true;
      api("quote", "POST", payload)
        .then((q) => active && Q(q))
        .catch((e) => {
          if (active) N(e.message);
        });
      return () => {
        active = false;
      };
    }
  }, [modal, cart, loc, mode, checkoutShop]);
  async function change(s: Row, i: Row, n: number) {
    await ensure();
    const other = rows.length && rows[0].restaurant !== s.id;
    if (other && !confirm("Start a new cart with this restaurant?")) return;
    C((prev) => {
      const a = other ? {} : { ...prev };
      if (n) a[i.id] = { ...i, qty: n };
      else delete a[i.id];
      return a;
    });
    key.current = crypto.randomUUID();
  }
  function swap(from: number, item: Row, n: number) {
    const current = cart[from];
    if (
      !current ||
      current.qty !== n ||
      current.restaurant !== item.restaurant ||
      cart[item.id]
    ) {
      N("Your cart changed. Please ask for a new comparison.");
      return false;
    }
    const next: Row = { ...cart, [item.id]: { ...item, qty: n } };
    delete next[from];
    C(next);
    key.current = crypto.randomUUID();
    return true;
  }
  function track(n: number) {
    O(n);
    M("Order DM-" + n);
  }
  function go(k: string) {
    setQuery("");
    G(k);
    M("");
    window.scrollTo(0, 0);
  }
  const tabs = customer
    ? ["Explore", "Saved", "Orders"]
    : ["Dashboard", "Orders"];
  const close = () => M("");
  return (
    <>
      <header>
        <div className="container bar">
          <button className="brand" onClick={() => go(tabs[0])}>
            <img src="/mark.svg" />
            DeliveryMesh <sup>AI</sup>
          </button>
          {customer && (
            <button
              className="place"
              onClick={() => {
                P(loc);
                M("Delivery location");
              }}
            >
              <MapPin />
              <div>
                <small>Deliver to</small>
                <span>{loc.address}</span>
              </div>
              <ChevronDown />
            </button>
          )}
          {customer && (
            <div className="finder">
              <Search />
              <input
                type="search"
                aria-label="Search dishes or restaurants"
                placeholder="Search dishes or restaurants"
                value={query}
                onChange={(e) => {
                  if (page !== "Explore") G("Explore");
                  setQuery(e.target.value);
                  window.scrollTo(0, 0);
                }}
              />
              {query && (
                <button aria-label="Clear search" onClick={() => setQuery("")}>
                  <X />
                </button>
              )}
            </div>
          )}
          <nav>
            {tabs.map((k, i) =>
              customer && i === 0 ? null : (
                <button
                  className={
                    page === k || (!customer && page === "Explore" && !i)
                      ? "selected"
                      : ""
                  }
                  title={k}
                  aria-label={k}
                  key={k}
                  onClick={async () => {
                    if (k === "Orders") await ensure();
                    go(k);
                  }}
                >
                  {k === "Saved" ? (
                    <Heart />
                  ) : k === "Orders" ? (
                    <ReceiptText />
                  ) : (
                    <Compass />
                  )}
                  <span>{k}</span>
                </button>
              ),
            )}
          </nav>
          <div className="row tools">
            {me && (
              <button
                aria-label="Notifications"
                onClick={() => {
                  refresh();
                  M("Notifications");
                }}
              >
                <Bell />
              </button>
            )}
            <button
              aria-label="Account"
              className="circle"
              onClick={() => M(me ? "Account" : "Sign in")}
            >
              <User />
            </button>
            {customer && (
              <button className="bag" onClick={() => M("Cart")}>
                <ShoppingBag />
                Cart <span>{count}</span>
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="container">
        {failure && (
          <div className="outage" role="status">
            <span>{failure}</span>
            <button className="link" onClick={load}>
              Retry
            </button>
          </div>
        )}
        {!ready || loading ? (
          <section className="waiting" aria-live="polite">
            <div className="editorial">
              <div className="story">
                <span className="kicker">DeliveryMesh</span>
                <h1>Local kitchens</h1>
                <p>
                  {failure
                    ? "Ordering is temporarily paused."
                    : "Finding restaurants near you…"}
                </p>
              </div>
            </div>
            <div className="gridCards" aria-hidden="true">
              {[0, 2, 3, 4].map((n) => (
                <img key={n} src={img("pick" + n)} alt="" />
              ))}
            </div>
          </section>
        ) : page === "Orders" ? (
          <Orders key={me?.id} open={track} />
        ) : customer ? (
          shops.length ? (
            <Discover
              key={page + identity + loc.lat + "/" + loc.lng}
              dishes={dishes}
              shops={shops}
              cart={cart}
              change={change}
              query={query}
              clear={() => setQuery("")}
              open={(s) => {
                H(s);
                M("Menu");
              }}
              faves={page === "Saved"}
            />
          ) : (
            <div className="panel emptyArea">
              <h2>No restaurants deliver to this pin</h2>
              <p>Select a service area to browse available kitchens.</p>
              <button
                className="primary"
                onClick={() => {
                  P(loc);
                  M("Delivery location");
                }}
              >
                Choose location
              </button>
            </div>
          )
        ) : (
          <Suspense key={me!.id} fallback={<p>Opening dashboard…</p>}>
            <div className="section">
              <h1>{me!.name}</h1>
              <p>{role} dashboard</p>
            </div>
            <Stats role={role} />
            {role === "admin" ? (
              <Admin shops={shops} refresh={refresh} />
            ) : role === "driver" ? (
              <Driver d={me!.profile} refresh={refresh} />
            ) : (
              <Manage s={me!.profile} refresh={refresh} />
            )}
            <Orders key={me?.id} open={track} />
          </Suspense>
        )}
        <footer>
          DeliveryMesh AI · Demo environment · Simulated checkout and delivery{" "}
          <button className="link" onClick={() => M("Sign in")}>
            Switch account
          </button>
        </footer>
      </main>
      {customer && ready && (
        <div hidden={!!modal}>
          <Miso
            key={identity}
            ensure={ensure}
            loc={loc}
            cart={cart}
            change={change}
            swap={swap}
            track={track}
            showCart={() => M("Cart")}
          />
        </div>
      )}
      {modal && (
        <Modal title={modal === "Menu" ? shop!.name : modal} close={close}>
          {modal === "Sign in" && (
            <>
              <Account
                finish={async (d) => {
                  resetChat((v) => v + 1);
                  C({});
                  const u = await session(d);
                  go(u.role === "customer" ? "Explore" : "Dashboard");
                }}
              />
              <button
                className="outline"
                onClick={async () => {
                  const d = await api("demo", "POST");
                  resetChat((v) => v + 1);
                  C({});
                  await session(d);
                  go("Explore");
                }}
              >
                Explore as a new guest
              </button>
            </>
          )}
          {modal === "Account" && me && (
            <>
              <p>
                {me.name} · {me.role} {me.sample ? "· Demo" : ""}
              </p>
              <button className="primary" onClick={() => M("Sign in")}>
                Sign in or register
              </button>
              <button
                className="outline"
                onClick={() => {
                  delete localStorage.dmToken;
                  location.reload();
                }}
              >
                Sign out
              </button>
            </>
          )}
          {modal === "Notifications" && (
            <>
              {!me?.notifications.length && <p>No updates yet.</p>}
              {me?.notifications.map((n: Row) => (
                <button
                  className="line"
                  key={n.id}
                  onClick={() => track(n.order_id)}
                >
                  DM-{n.order_id} · {n.message.replaceAll("_", " ")}
                </button>
              ))}
            </>
          )}
          {modal === "Delivery location" && (
            <>
              {!!me?.addresses?.length && (
                <details>
                  <summary>Saved addresses</summary>
                  <div className="stack">
                    {me.addresses.map((a: Row) => (
                      <button
                        className="link"
                        key={a.id}
                        onClick={() => P(point(a))}
                      >
                        {a.address}
                      </button>
                    ))}
                  </div>
                </details>
              )}
              <Location value={p} set={P} />
              <button
                className="primary"
                onClick={async () => {
                  const next = await api(
                    "storefront?lat=" + p.lat + "&lng=" + p.lng,
                  );
                  const clearCart =
                    count > 0 &&
                    !next.shops.some((s: Row) => s.id === payload.restaurant);
                  if (
                    clearCart &&
                    !confirm(
                      "Your current kitchen cannot deliver there. Clear your cart and change location?",
                    )
                  )
                    return;
                  await ensure();
                  await api("addresses", "POST", p);
                  if (clearCart) C({});
                  setQuery("");
                  resetChat((n) => n + 1);
                  L(p);
                  key.current = crypto.randomUUID();
                  U(await api("me"));
                  close();
                }}
              >
                Save delivery location
              </button>
            </>
          )}
          {modal === "Menu" && shop && (
            <>
              <Menu shop={shop} change={change} cart={cart} />
              {count > 0 && (
                <button className="primary sticky" onClick={() => M("Cart")}>
                  View cart · {count} items
                </button>
              )}
            </>
          )}
          {modal === "Cart" &&
            (!count ? (
              <>
                <p>Your cart is empty.</p>
                <button className="primary" onClick={() => go("Explore")}>
                  Explore restaurants
                </button>
              </>
            ) : (
              <>
                <h3>{checkoutShop?.name}</h3>
                {rows.map((i) => (
                  <div key={i.id} className="line">
                    <img src={img(i.image)} />
                    <div className="grow">
                      <b>{i.name}</b>
                      <p>{money(i.price * i.qty)}</p>
                    </div>
                    <Qty
                      n={i.qty}
                      set={(n) =>
                        change(checkoutShop || { id: i.restaurant }, i, n)
                      }
                    />
                  </div>
                ))}
                <button
                  className="link"
                  onClick={() => {
                    P(loc);
                    M("Delivery location");
                  }}
                >
                  <MapPin />
                  {loc.address}
                </button>
                <label>
                  Simulated payment
                  <select
                    value={mode}
                    onChange={(e) => {
                      A(e.target.value);
                      key.current = crypto.randomUUID();
                    }}
                  >
                    <option value="success">Successful payment</option>
                    <option value="failure">Failed payment</option>
                    <option value="delayed">Delayed payment</option>
                  </select>
                </label>
                <p>
                  {payload.auto
                    ? "Automatic demo · about 40 seconds"
                    : "Manual · restaurant and driver must accept in their dashboards"}
                </p>
                {quote && (
                  <div className="between">
                    Delivery {money(quote.fee)} · {quote.eta} min
                    <b>Total {money(quote.total)}</b>
                  </div>
                )}
                <button
                  className="primary"
                  disabled={!quote || busy}
                  onClick={async () => {
                    B(true);
                    try {
                      const r = await api(
                        "orders",
                        "POST",
                        { ...payload, expected: quote?.total },
                        key.current,
                      );
                      C({});
                      key.current = crypto.randomUUID();
                      track(r.id);
                    } finally {
                      B(false);
                    }
                  }}
                >
                  {busy ? "Submitting…" : "Place order"}
                </button>
              </>
            ))}
          {modal.startsWith("Order DM") && <Tracking id={oid} role={role} />}
        </Modal>
      )}
      {toast && (
        <button className="toast" role="alert" onClick={() => N("")}>
          {toast}
        </button>
      )}
    </>
  );
}
createRoot(document.querySelector("#root")!).render(<App />);
