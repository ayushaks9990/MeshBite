import { useState, useEffect } from "react";
import { BarChart, Bar, Tooltip, XAxis, ResponsiveContainer } from "recharts";
import {
  Account,
  api,
  home,
  Location,
  Modal,
  money,
  notice,
  type Point,
  type Row,
} from "../common";
import Driver from "../driver/Driver";
import Manage from "../restaurant/Manage";
export function Stats({ role }: { role: string }) {
  const [stats, S] = useState<Row>();
  useEffect(() => {
    const load = () => api("stats").then(S);
    load();
    const id = setInterval(load, 10000);
    return () => clearInterval(id);
  }, []);
  if (!stats || (role === "admin" && !stats.counts)) return null;
  return (
    <div className="panel">
      <div className="between wrap">
        <h3>
          {role === "driver"
            ? "Earnings"
            : role === "admin"
              ? "Delivered value"
              : "Food revenue"}{" "}
          · {money(stats.revenue)}
        </h3>
        <small>Last 7 days with orders</small>
      </div>
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={stats.series}>
          <XAxis dataKey="day" tickFormatter={(s) => s.slice(5)} />
          <Tooltip />
          <Bar dataKey="revenue" fill="#197453" radius={5} />
        </BarChart>
      </ResponsiveContainer>
      {role === "admin" && (
        <>
          <p>
            Redis {stats.redis ? "online" : "unavailable"} · Worker{" "}
            {stats.worker ? "online" : "heartbeat missing"} · {stats.backlog}{" "}
            unsent events
          </p>
          <div className="row wrap">
            {stats.counts.map((r: Row) => (
              <span key={r.status} className="pill">
                {r.status} {r.n}
              </span>
            ))}
          </div>
          <p>Recent dead letters · {stats.failures.length}</p>
        </>
      )}
    </div>
  );
}
export default function Dashboard({
  shops,
  refresh,
}: {
  shops: Row[];
  refresh: () => void;
}) {
  const [data, D] = useState<Row>(),
    [edit, E] = useState<Row>(),
    [zone, Z] = useState<Row>(),
    [p, P] = useState<Point>(home),
    [tab, T] = useState("Accounts"),
    [filter, F] = useState(""),
    [rid, R] = useState(0),
    [modal, M] = useState(false);
  const load = () => {
    api("admin").then(D);
    refresh();
  };
  useEffect(() => {
    api("admin").then(D);
  }, []);
  if (!data) return null;
  const shop = shops.find((s) => s.id === rid) || shops[0];
  return (
    <section className="section stack">
      <div className="row wrap">
        {["Accounts", "Restaurants", "Zones", "Simulator"].map((k) => (
          <button
            key={k}
            onClick={() => T(k)}
            className={"pill " + (tab === k ? "on" : "")}
          >
            {k}
          </button>
        ))}
      </div>
      {tab === "Accounts" && (
        <>
          <div className="between">
            <input
              placeholder="Search name, email or role"
              onChange={(e) => F(e.target.value.toLowerCase())}
            />
            <button className="primary" onClick={() => M(true)}>
              Add account
            </button>
          </div>
          {data.users
            .filter(
              (u: Row) =>
                u.role !== "admin" &&
                [u.email, u.name, u.role]
                  .join(" ")
                  .toLowerCase()
                  .includes(filter),
            )
            .map((u: Row) => (
              <button className="line" key={u.id} onClick={() => E(u)}>
                <div className="grow">
                  <b>
                    {u.name} · {u.role}
                  </b>
                  <p>
                    {u.email} {u.sample ? "· Sample" : ""}
                  </p>
                </div>
                {u.active ? "Manage" : "Disabled"}
              </button>
            ))}
        </>
      )}
      {modal && (
        <Modal title="Add account" close={() => M(false)}>
          <Account
            admin
            register
            finish={() => {
              M(false);
              load();
            }}
          />
        </Modal>
      )}
      {edit && (
        <Modal title="Manage account" close={() => E(undefined)}>
          <label>
            Name
            <input
              value={edit.name}
              onChange={(e) => E({ ...edit, name: e.target.value })}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={edit.active}
              onChange={() => E({ ...edit, active: !edit.active })}
            />{" "}
            Enabled
          </label>
          <button
            className="primary"
            onClick={async () => {
              await api("admin/" + edit.id, "PUT", {
                name: edit.name,
                active: edit.active,
              });
              E(undefined);
              load();
            }}
          >
            Save
          </button>
          {edit.role === "driver" && <Driver d={edit} refresh={load} />}
        </Modal>
      )}
      {tab === "Restaurants" && shop && (
        <>
          <select value={shop.id} onChange={(e) => R(+e.target.value)}>
            {shops.map((s) => (
              <option value={s.id} key={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <Manage key={shop.id} s={shop} refresh={load} />
        </>
      )}
      {tab === "Zones" && (
        <>
          <button
            className="primary"
            onClick={() => {
              Z({});
              P({ lat: home.lat, lng: home.lng });
            }}
          >
            Add zone
          </button>
          {data.zones.map((z: Row) => (
            <button
              className="line"
              key={z.id}
              onClick={() => {
                Z(z);
                P({ lat: z.lat, lng: z.lng });
              }}
            >
              {z.name} · {z.radius} km
            </button>
          ))}
        </>
      )}
      {zone && (
        <Modal title="Delivery zone" close={() => Z(undefined)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("zones?uid=" + (zone.id || 0), "POST", {
                ...Object.fromEntries(new FormData(e.currentTarget)),
                ...p,
              });
              Z(undefined);
              load();
            }}
          >
            <input
              required
              name="name"
              defaultValue={zone.name}
              placeholder="Zone name"
            />
            <input
              required
              name="radius"
              defaultValue={zone.radius}
              placeholder="Radius in km"
            />
            <Location value={p} set={P} />
            <button className="primary">Save zone</button>
          </form>
        </Modal>
      )}
      {tab === "Simulator" && (
        <div className="panel stack">
          <h3>Generate three sample orders</h3>
          {["success", "failure", "delayed"].map((m) => (
            <button
              className="outline"
              key={m}
              onClick={async () =>
                notice(
                  "Orders created · " +
                    (await api("traffic?count=3&mode=" + m, "POST")).join(", "),
                )
              }
            >
              {m} payment
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
