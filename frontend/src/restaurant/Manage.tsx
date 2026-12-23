import { useState, useEffect } from "react";
import {
  api,
  img,
  Location,
  Modal,
  money,
  notice,
  point,
  type Row,
} from "../common";
export default function Manage({
  s,
  refresh,
}: {
  s: Row;
  refresh: () => void;
}) {
  const [items, I] = useState<Row[]>([]),
    [dish, D] = useState<Row>(),
    [data, A] = useState<Row>(),
    [edit, E] = useState(false),
    [p, P] = useState(point(s)),
    [image, F] = useState("bowl");
  const load = () => api("menu/" + s.id).then(I);
  useEffect(() => {
    load();
  }, [s.id]);
  function open(i: Row) {
    D(i);
    F(i.image || s.image);
  }
  return (
    <section className="section">
      <div className="between wrap">
        <h2>{s.name}</h2>
        <div className="row wrap">
          <button className="pill" onClick={() => E(true)}>
            Settings
          </button>
          <button
            className="pill"
            onClick={() => api("insights/" + s.id).then(A)}
          >
            Review insights
          </button>
          <button
            className="primary"
            onClick={() =>
              open({ veg: true, available: true, category: s.cuisine })
            }
          >
            Add food
          </button>
        </div>
      </div>
      {data && (
        <div className="panel">
          <p>{data.summary}</p>
          {data.top.map((r: Row) => (
            <p key={r.name}>
              {r.name} · {r.units} sold
            </p>
          ))}
        </div>
      )}
      {items.map((i) => (
        <button key={i.id} className="line" onClick={() => open(i)}>
          <img src={img(i.image)} />
          <div className="grow">
            <b>{i.name}</b>
            <p>
              {money(i.price)} · {i.available ? "Available" : "Sold out"}
            </p>
          </div>
          Edit
        </button>
      ))}
      {edit && (
        <Modal title="Restaurant settings" close={() => E(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              await api("restaurants/" + s.id, "PUT", {
                ...Object.fromEntries(f),
                ...p,
                opened: f.has("opened"),
              });
              E(false);
              refresh();
            }}
          >
            {["name", "cuisine", "prep"].map((k) => (
              <label key={k}>
                {k === "prep" ? "Prep minutes" : k}
                <input name={k} required defaultValue={s[k]} />
              </label>
            ))}
            <label>
              <input name="opened" type="checkbox" defaultChecked={s.opened} />{" "}
              Open for orders
            </label>
            <Location value={p} set={P} />
            <button className="primary">Save restaurant</button>
          </form>
        </Modal>
      )}
      {dish && (
        <Modal
          title={dish.id ? "Edit food" : "New food"}
          close={() => D(undefined)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              await api("menu/" + s.id, "POST", {
                ...Object.fromEntries(f),
                id: dish.id,
                image,
                veg: f.has("veg"),
                available: f.has("available"),
              });
              D(undefined);
              await load();
              refresh();
            }}
          >
            {["name", "category", "price", "tags"].map((k) => (
              <label key={k}>
                {k}
                <input
                  name={k}
                  required={k !== "tags"}
                  type={k === "price" ? "number" : "text"}
                  defaultValue={dish[k]}
                />
              </label>
            ))}
            {["veg", "available"].map((k) => (
              <label key={k}>
                <input name={k} type="checkbox" defaultChecked={dish[k]} /> {k}
              </label>
            ))}
            <img width={90} src={img(image)} />
            <label>
              Food photo · up to 128 KB
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    if (f.size > 131072) {
                      notice("Choose a smaller image");
                      return;
                    }
                    const r = new FileReader();
                    r.onload = () => F(String(r.result));
                    r.readAsDataURL(f);
                  }
                }}
              />
            </label>
            <button className="primary">Save food</button>
          </form>
        </Modal>
      )}
    </section>
  );
}
