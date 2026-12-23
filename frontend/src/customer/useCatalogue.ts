import { useEffect, useState } from "react";
import { api, type Point, type Row } from "../common";

type Catalogue = { shops: Row[]; dishes: Row[] };
export function useCatalogue(location: Point, customer: boolean) {
  const [data, set] = useState<Catalogue>();
  const [failure, fail] = useState("");
  const [revision, update] = useState(0);
  const [lastPin, record] = useState("");
  const pin = [location.lat, location.lng, customer].join("/");
  const reload = () => update((n) => n + 1);
  useEffect(() => {
    let stopped = false,
      attempt = 0,
      timer: number | undefined;
    const request = new AbortController();
    const qs = "?lat=" + location.lat + "&lng=" + location.lng;
    async function read() {
      try {
        const result = await api(
          (customer ? "storefront" : "restaurants") + qs,
          "GET",
          undefined,
          undefined,
          AbortSignal.any([request.signal, AbortSignal.timeout(18000)]),
        );
        const value = customer ? result : { shops: result, dishes: [] };
        if (!Array.isArray(value?.shops) || !Array.isArray(value?.dishes))
          throw Error("Invalid catalogue response");
        if (!stopped) {
          set(value);
          record(pin);
          fail("");
        }
      } catch (error) {
        if (stopped) return;
        const reason = error instanceof Error ? error.message : "";
        fail(
          reason.includes("HTML")
            ? "This host is serving a web page at the API route. Open the Docker web service URL."
            : "The ordering service is reconnecting. Retrying automatically.",
        );
        if (reason.includes("HTML")) return;
        if (attempt < 6)
          timer = window.setTimeout(
            read,
            Math.min(15000, 1200 * 2 ** attempt++),
          );
        else
          fail(
            "We couldn't connect to the ordering service. Check the web service health and retry.",
          );
      }
    }
    window.addEventListener("online", reload);
    fail("");
    read();
    return () => {
      stopped = true;
      request.abort();
      window.clearTimeout(timer);
      window.removeEventListener("online", reload);
    };
  }, [pin, revision]);
  const active = lastPin === pin ? data : undefined;
  return {
    shops: active?.shops || [],
    dishes: active?.dishes || [],
    loading: !active,
    failure,
    reload,
  };
}
