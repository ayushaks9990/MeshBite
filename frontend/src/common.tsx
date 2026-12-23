import { useState, useRef, useEffect, type ReactNode } from "react";
import L from "leaflet";
import { LocateFixed, X } from "lucide-react";
export type Row = Record<string, any>;
export type Point = { lat: number; lng: number; address?: string };
export const base = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export const home = {
  lat: 22.552,
  lng: 88.353,
  address: "Park Street, Kolkata",
};
export const point = (d: Row): Point => ({
  lat: d.lat,
  lng: d.lng,
  address: d.address,
});
export const img = (s: string) =>
  s?.startsWith("upload-")
    ? base + "/api/photos/" + s.slice(7)
    : s?.startsWith("data:")
      ? s
      : "/food/" + (s || "bowl") + ".jpg";
export const money = (v: number) => "₹" + v.toLocaleString("en-IN");
export const label = (s: string) => s.replaceAll("_", " ");
export const done = (s: string) =>
  ["cancelled", "payment_failed", "delivered", "refunded"].includes(s);
export function notice(message: string) {
  window.dispatchEvent(new CustomEvent("notice", { detail: message }));
}
export async function api(
  path: string,
  method = "GET",
  data?: unknown,
  key?: string,
  signal?: AbortSignal,
) {
  const token = localStorage.dmToken;
  const res = await fetch(base + "/api/" + path, {
    method,
    signal,
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(data !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: data !== undefined ? JSON.stringify(data) : undefined,
  });
  if (res.ok && res.headers.get("content-type")?.includes("text/html"))
    throw Error("The API returned HTML. Open the Docker web service URL.");
  const obj = await res.json().catch(() => null);
  if (!res.ok || (obj === null && path !== "cart")) {
    const d = obj?.detail;
    throw Error(
      Array.isArray(d)
        ? d.map((x) => x.loc.at(-1) + " · " + x.msg).join(", ")
        : d || "Service is starting. Please retry in a moment.",
    );
  }
  return obj;
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [close]);
  return (
    <div
      className="shade"
      onMouseDown={(e) => e.target === e.currentTarget && close()}
    >
      <section role="dialog" aria-label={title} className="modal">
        <div className="between">
          <h2>{title}</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
export function MapView({
  value,
  onChange,
  order,
}: {
  value: Point;
  onChange?: (v: Point) => void;
  order?: Row;
}) {
  const box = useRef<HTMLDivElement>(null),
    map = useRef<L.Map | null>(null),
    layers = useRef<L.LayerGroup | null>(null);
  const cb = useRef(onChange);
  cb.current = onChange;
  useEffect(() => {
    const m = L.map(box.current!, { scrollWheelZoom: false }).setView(
      [value.lat, value.lng],
      14,
    );
    map.current = m;
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(m);
    layers.current = L.layerGroup().addTo(m);
    m.on("click", (e) =>
      cb.current?.({
        lat: +e.latlng.lat.toFixed(6),
        lng: +e.latlng.lng.toFixed(6),
      }),
    );
    return () => {
      m.remove();
    };
  }, []);
  useEffect(() => {
    const m = map.current!,
      g = layers.current!;
    g.clearLayers();
    const pin = (lat: number, lng: number, color: string, text: string) =>
      L.circleMarker([lat, lng], {
        radius: 9,
        color: "white",
        weight: 3,
        fillOpacity: 1,
        fillColor: color,
      })
        .addTo(g)
        .bindTooltip(text, {
          permanent: true,
          direction: "top",
          offset: [0, -10],
        });
    pin(value.lat, value.lng, "#12503e", order ? "Drop-off" : "Selected");
    if (order) {
      const ends: L.LatLngTuple[] = [
        [order.shop_lat, order.shop_lng],
        [value.lat, value.lng],
      ];
      L.polyline(ends, { dashArray: "5 8", color: "#50555a" }).addTo(g);
      pin(order.shop_lat, order.shop_lng, "#333", "Kitchen");
      if (order.driver_lat != null) {
        ends.push([order.driver_lat, order.driver_lng]);
        pin(order.driver_lat, order.driver_lng, "#07895f", "Driver");
      }
      m.fitBounds(ends, { padding: [35, 40], maxZoom: 16, animate: false });
    } else m.panTo([value.lat, value.lng]);
  }, [value.lat, value.lng, order]);
  return <div ref={box} className="map" />;
}
export function Location({
  value,
  set,
}: {
  value: Point;
  set: (p: Point) => void;
}) {
  const [areas, setAreas] = useState<Row[]>([]);
  useEffect(() => {
    api("areas")
      .then(setAreas)
      .catch(() => notice("Area list unavailable. Choose a pin or retry."));
  }, []);
  const update = (p: Point) => {
    if (
      Number.isFinite(p.lat) &&
      Number.isFinite(p.lng) &&
      Math.abs(p.lat) <= 85 &&
      Math.abs(p.lng) <= 180
    )
      set({ ...value, ...p });
  };
  return (
    <>
      {!!areas.length && (
        <label>
          Service area
          <select
            aria-label="Service area"
            value={
              areas.find((a) => a.lat === value.lat && a.lng === value.lng)
                ?.id || ""
            }
            onChange={(e) => {
              const a = areas.find((a) => a.id === Number(e.target.value));
              if (a)
                update({
                  lat: a.lat,
                  lng: a.lng,
                  ...(value.address === undefined ? {} : { address: a.name }),
                });
            }}
          >
            <option value="">Custom location</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="between">
        <b>Choose a map pin</b>
        <button
          type="button"
          className="link"
          onClick={() =>
            navigator.geolocation?.getCurrentPosition(
              (p) =>
                update({ lat: p.coords.latitude, lng: p.coords.longitude }),
              () => notice("Location unavailable. Select a pin instead."),
            )
          }
        >
          <LocateFixed />
          Use GPS
        </button>
      </div>
      <MapView value={value} onChange={update} />
      <div className="pair">
        {(["lat", "lng"] as const).map((k) => (
          <label key={k}>
            {k === "lat" ? "Latitude" : "Longitude"}
            <input
              type="number"
              step="any"
              required
              value={value[k]}
              onChange={(e) => update({ ...value, [k]: +e.target.value })}
            />
          </label>
        ))}
      </div>
      {value.address !== undefined && (
        <label>
          Address
          <input
            required
            value={value.address}
            onChange={(e) => set({ ...value, address: e.target.value })}
          />
        </label>
      )}
    </>
  );
}
export function Account({
  finish,
  register = false,
  admin = false,
}: {
  finish: (data: Row) => void;
  register?: boolean;
  admin?: boolean;
}) {
  const [reg, R] = useState(register),
    [role, S] = useState("customer"),
    [p, P] = useState<Point>(home);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const b = Object.fromEntries(new FormData(e.currentTarget));
        finish(
          await api(
            reg ? "register" : "login",
            "POST",
            reg ? { ...b, role, ...p } : b,
          ),
        );
      }}
    >
      {reg && (
        <>
          <label>
            Account type
            <select value={role} onChange={(e) => S(e.target.value)}>
              <option value="customer">Customer</option>
              <option value="restaurant">Restaurant</option>
              <option value="driver">Driver</option>
            </select>
          </label>
          <label>
            {role === "restaurant" ? "Restaurant name" : "Name"}
            <input name="name" required minLength={2} />
          </label>
          {role === "restaurant" && (
            <label>
              Cuisine
              <input name="cuisine" required />
            </label>
          )}
        </>
      )}
      <label>
        Email
        <input type="email" name="email" required />
      </label>
      <label>
        Password
        <input
          type="password"
          name="password"
          required
          minLength={8}
          placeholder="At least 8 characters"
        />
      </label>
      {reg && <Location value={p} set={P} />}
      <button className="primary">{reg ? "Create account" : "Sign in"}</button>
      {!admin && (
        <button type="button" className="link" onClick={() => R(!reg)}>
          {reg
            ? "Already registered? Sign in"
            : "Create a customer, restaurant or driver account"}
        </button>
      )}
    </form>
  );
}
