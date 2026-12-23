import { useEffect, useState } from "react";
import {
  api,
  base,
  done,
  label,
  MapView,
  money,
  notice,
  type Row,
} from "../common";
import { ChevronRight, Radio } from "lucide-react";
export function Orders({ open }: { open: (n: number) => void }) {
  const [items, I] = useState<Row[]>([]),
    [offset, O] = useState(0);
  useEffect(() => {
    let live = true;
    const load = () => api("orders?offset=" + offset).then((r) => live && I(r));
    load();
    const ws = new WebSocket(
      (base || location.origin).replace(/^http/, "ws") + "/ws/inbox",
    );
    ws.onopen = () => ws.send(localStorage.dmToken);
    ws.onmessage = (e) => {
      if (JSON.parse(e.data).refresh) load();
    };
    const t = setInterval(load, 4000);
    return () => {
      live = false;
      clearInterval(t);
      ws.close();
    };
  }, [offset]);
  return (
    <section className="section">
      <div className="between">
        <h2>Orders</h2>
        <small>Updated every 4s</small>
      </div>
      {!items.length && <p>No orders here yet.</p>}
      {items.map((o) => (
        <button key={o.id} onClick={() => open(o.id)} className="line">
          <div className="grow">
            <small>
              DM-{o.id} · {new Date(o.created * 1000).toLocaleString()}
            </small>
            <h3>{o.shop}</h3>
            <p>{o.summary}</p>
          </div>
          <div className="right">
            <strong>{money(o.total)}</strong>
            <p className="status">{label(o.status)}</p>
          </div>
          <ChevronRight />
        </button>
      ))}
      <div className="between">
        <button disabled={!offset} onClick={() => O(offset - 50)}>
          Previous
        </button>
        <button disabled={items.length < 50} onClick={() => O(offset + 50)}>
          Next
        </button>
      </div>
    </section>
  );
}
const flow: Record<string, string[]> = {
  confirmed: ["accepted", "reject"],
  accepted: ["preparing"],
  driver_offered: ["driver_assigned", "decline"],
  driver_assigned: ["ready"],
  ready: ["picked_up", "simulate"],
  picked_up: ["out_for_delivery", "simulate"],
  out_for_delivery: ["delivered", "simulate"],
};
const names: Record<string, string> = {
  accepted: "Accept order",
  driver_assigned: "Accept offer",
  preparing: "Start cooking",
  ready: "Mark ready",
  picked_up: "Confirm pickup",
  out_for_delivery: "Start delivery",
  delivered: "Complete delivery",
  simulate: "Simulate route",
};
export function Tracking({ id, role }: { id: number; role: string }) {
  const [o, O] = useState<Row>(),
    [msg, M] = useState(""),
    [live, L] = useState(false);
  useEffect(() => {
    let active = true;
    const load = () =>
      api("orders/" + id)
        .then((r) => {
          if (active) O(r);
        })
        .catch(() => {
          if (active) M("This order is no longer accessible.");
        });
    load();
    const ws = new WebSocket(
      (base || location.origin).replace(/^http/, "ws") + "/ws/" + id,
    );
    ws.onopen = () => ws.send(localStorage.dmToken);
    ws.onmessage = (e) => {
      L(true);
      O(JSON.parse(e.data));
    };
    ws.onclose = () => L(false);
    const t = setInterval(() => {
      if (ws.readyState !== WebSocket.OPEN) load();
    }, 3000);
    return () => {
      active = false;
      clearInterval(t);
      ws.close();
    };
  }, [id]);
  if (o?.released)
    return <p>Offer declined. You’re available for a new delivery.</p>;
  if (!o) return <p>{msg || "Loading order…"}</p>;
  const s = o.status;
  const actions = (flow[s] || []).filter(
    (a) =>
      role === "admin" ||
      (role === "restaurant" &&
        ["accepted", "reject", "preparing", "ready"].includes(a)) ||
      (role === "driver" &&
        [
          "driver_assigned",
          "decline",
          "picked_up",
          "out_for_delivery",
          "delivered",
          "simulate",
        ].includes(a)),
  );
  if (
    ["customer", "admin"].includes(role) &&
    !done(s) &&
    !["picked_up", "out_for_delivery", "refund_pending"].includes(s)
  )
    actions.push("cancel");
  return (
    <>
      <div className="between">
        <h3>{o.shop}</h3>
        <span className="status">
          {live && !done(s) && <Radio />}
          {label(s)}
        </span>
      </div>
      <p>
        {o.reason || o.address} · {o.auto ? "Simulation" : "Manual"} ·{" "}
        {o.payment}
      </p>
      {o.lat != null && (
        <MapView value={{ lat: o.lat, lng: o.lng }} order={o} />
      )}
      <div className="between">
        <b>{o.driver_name || "No driver yet"}</b>
        <span>{done(s) ? label(s) : "Est. " + o.eta + " min"}</span>
      </div>
      <div className="row wrap">
        {actions.map((a) => (
          <button
            key={a}
            className={
              ["reject", "decline", "cancel"].includes(a)
                ? "outline"
                : "primary"
            }
            onClick={async () => {
              await api("orders/" + id + "/" + a, "POST").then(O);
              notice("Order updated");
            }}
          >
            {names[a] || label(a)}
          </button>
        ))}
      </div>
      <div className="timeline">
        {o.history.map((h: Row, i: number) => (
          <p key={i}>
            {label(h.action)}{" "}
            <small>{new Date(h.created * 1000).toLocaleTimeString()}</small>
          </p>
        ))}
      </div>
      {o.items.map((i: Row) => (
        <div className="between" key={i.item}>
          {i.qty} × {i.name}
          <b>{money(i.price * i.qty)}</b>
        </div>
      ))}
      <div className="between">
        Delivery {money(o.fee)}
        <b>Total {money(o.total)}</b>
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const q = new FormData(e.currentTarget).get("question");
          const r = await api(
            "support/" +
              id +
              "?q=" +
              encodeURIComponent(String(q || "Explain status")),
          );
          M(r.message + " · " + r.elapsed + "s since last update");
        }}
      >
        <input
          name="question"
          maxLength={180}
          placeholder="Ask about status, payment or ETA"
        />
        <button className="link">Ask order support</button>
      </form>
      {msg && <p>{msg}</p>}
      {s === "delivered" && !o.reviewed && role === "customer" && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await api(
              "review/" + id,
              "POST",
              Object.fromEntries(new FormData(e.currentTarget)),
            );
            O({ ...o, reviewed: true });
            notice("Review saved");
          }}
        >
          <label>
            Rate your meal
            <select name="rating">
              {[5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>
                  {n} stars
                </option>
              ))}
            </select>
          </label>
          <input name="comment" placeholder="How was it?" required />
          <button className="primary">Submit review</button>
        </form>
      )}
    </>
  );
}
