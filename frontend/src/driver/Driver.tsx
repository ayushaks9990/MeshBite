import { useState } from "react";
import { api, Location, notice, type Row } from "../common";
export default function Driver({
  d,
  refresh,
}: {
  d: Row;
  refresh: () => void;
}) {
  const [p, P] = useState({ lat: d.lat, lng: d.lng }),
    [online, V] = useState(d.online);
  return (
    <div className="panel stack">
      <h3>Driver availability</h3>
      <label>
        <input type="checkbox" checked={online} onChange={() => V(!online)} />{" "}
        Online for manual assignments
      </label>
      <Location value={p} set={P} />
      <button
        className="primary"
        onClick={async () => {
          await api("drivers/" + d.id, "PUT", { ...p, online });
          refresh();
          notice("Driver updated");
        }}
      >
        Share location & save
      </button>
    </div>
  );
}
