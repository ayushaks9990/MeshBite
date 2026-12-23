import { useEffect, useState, useRef } from "react";
import { ArrowUp, Plus, RotateCcw, Sparkles, X } from "lucide-react";
import { api, img, money, type Point, type Row } from "../common";

type Props = {
  ensure: () => Promise<Row>;
  loc: Point;
  cart: Row;
  change: (s: Row, i: Row, n: number) => void;
  track: (id: number) => void;
  swap: (from: number, item: Row, n: number) => boolean;
  showCart: () => void;
};
export default function Miso({
  ensure,
  loc,
  cart,
  change,
  track,
  swap,
  showCart,
}: Props) {
  const [open, toggle] = useState(false),
    [messages, set] = useState<Row[]>([]),
    [busy, wait] = useState(false),
    [prompt, type] = useState("");
  const scroll = useRef<HTMLDivElement>(null),
    input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (open && scroll.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
    if (!busy && open) input.current?.focus();
  }, [messages, open, busy]);
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") toggle(false);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);
  async function ask(text: string) {
    if (busy || !text.trim()) return;
    wait(true);
    type("");
    const context = messages.at(-1)?.context || "";
    set((prev) => [...prev.slice(-18), { mine: true, message: text }]);
    try {
      await ensure();
      const answer = await api("chat", "POST", {
        message: text,
        context,
        lat: loc.lat,
        lng: loc.lng,
        cart: Object.fromEntries(Object.values(cart).map((i) => [i.id, i.qty])),
      });
      set((prev) => [...prev, answer]);
    } catch (e) {
      set((prev) => [...prev, { message: (e as Error).message }]);
    } finally {
      wait(false);
    }
  }
  if (!open)
    return (
      <button className="ask" onClick={() => toggle(true)}>
        <Sparkles />
        Ask Miso
      </button>
    );
  return (
    <section role="dialog" aria-label="Miso assistant" className="miso">
      <div className="mast row">
        <div className="glint">
          <Sparkles />
        </div>
        <div className="grow">
          <h3>Miso</h3>
          <small>Your food assistant</small>
        </div>
        <button
          aria-label="Clear chat"
          disabled={busy}
          onClick={() => {
            set([]);
            type("");
          }}
        >
          <RotateCcw />
        </button>
        <button aria-label="Close chat" onClick={() => toggle(false)}>
          <X />
        </button>
      </div>
      <div ref={scroll} className="convo" aria-live="polite">
        {!messages.length && (
          <>
            <h2>What sounds good?</h2>
            <p>
              Tell me what you’re craving and your budget. I can also check an
              order or look for a cheaper swap.
            </p>
            <div className="ideas">
              {[
                "Veg for two under ₹500",
                "Spicy chicken",
                "Save on my cart",
                "Track my order",
              ].map((t) => (
                <button key={t} onClick={() => ask(t)}>
                  {t}
                </button>
              ))}
            </div>
          </>
        )}
        {messages.map((m, j) => (
          <div key={j} className={m.mine ? "mine" : "answer"}>
            {m.agent && (
              <small>
                {m.agent}
                {m.source === "Groq" ? " · Groq" : ""}
              </small>
            )}
            <div>{m.message}</div>
            {m.items?.map((i: Row) => {
              const qty = m.quantity,
                old = cart[i.id]?.qty || 0;
              const disabled = m.replace_id
                ? !cart[m.replace_id] || !!old || cart[m.replace_id].qty !== qty
                : old + qty > 20;
              return (
                <div className="suggest row" key={i.id}>
                  <img src={img(i.image)} alt="" />
                  <div className="grow">
                    <b>{i.name}</b>
                    <small>
                      {i.shop}
                      {i.eta ? " · " + i.eta + " min" : ""}
                    </small>
                    {qty} × {money(i.price)} · {i.veg ? "Veg" : "Non-veg"}
                  </div>
                  <button
                    aria-label={(m.replace_id ? "Swap for " : "Add ") + i.name}
                    disabled={disabled}
                    onClick={() => {
                      if (m.replace_id) {
                        if (swap(m.replace_id, i, qty)) {
                          toggle(false);
                          showCart();
                        }
                      } else change({ id: i.restaurant }, i, old + qty);
                    }}
                  >
                    {m.replace_id ? (
                      "Swap"
                    ) : (
                      <>
                        {old || ""}
                        <Plus />
                      </>
                    )}
                  </button>
                </div>
              );
            })}
            {m.order_id && (
              <button
                className="outline"
                onClick={() => {
                  toggle(false);
                  track(m.order_id);
                }}
              >
                View order
              </button>
            )}
          </div>
        ))}
        {busy && <small>Checking…</small>}
      </div>
      <div className="chatBottom">
        {!!Object.keys(cart).length && (
          <div className="between">
            <button
              className="link"
              disabled={busy}
              onClick={() => ask("Save on my cart")}
            >
              Compare prices
            </button>
            <button
              onClick={() => {
                toggle(false);
                showCart();
              }}
            >
              View cart →
            </button>
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(prompt);
          }}
        >
          <input
            aria-label="Message Miso"
            placeholder="Ask Miso anything about your meal…"
            ref={input}
            maxLength={250}
            value={prompt}
            onChange={(e) => type(e.target.value)}
          />
          <button aria-label="Send" disabled={busy || !prompt.trim()}>
            <ArrowUp />
          </button>
        </form>
        <small>Menu requests may use Groq. Leave out personal details.</small>
      </div>
    </section>
  );
}
