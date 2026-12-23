import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Rate } from "./types";

const MAX_POINTS = 60;

/** Subscribes to the backend's Server-Sent Events stream.
 *  - `traffic` events update live throughput per interface.
 *  - `update` events call `onUpdate` (debounced) so the dashboard refetches. */
export function useStream(onUpdate: () => void) {
  const [connected, setConnected] = useState(false);
  const [rates, setRates] = useState<Record<string, Rate>>({});
  const [lastTick, setLastTick] = useState<number | null>(null);
  const cb = useRef(onUpdate);
  cb.current = onUpdate;

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const es = new EventSource(api.streamUrl);

    es.addEventListener("hello", () => setConnected(true));
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false); // EventSource reconnects by itself

    es.addEventListener("update", () => {
      clearTimeout(timer);
      timer = setTimeout(() => cb.current(), 250);
    });

    es.addEventListener("traffic", (e) => {
      const msg = JSON.parse((e as MessageEvent).data) as {
        ts: number; rates: Record<string, { rx_bps: number; tx_bps: number }>;
      };
      setLastTick(msg.ts * 1000);
      setRates((prev) => {
        const next: Record<string, Rate> = { ...prev };
        for (const [name, r] of Object.entries(msg.rates)) {
          const old = prev[name];
          next[name] = {
            rx_bps: r.rx_bps,
            tx_bps: r.tx_bps,
            rx_hist: [...(old?.rx_hist ?? []), r.rx_bps].slice(-MAX_POINTS),
            tx_hist: [...(old?.tx_hist ?? []), r.tx_bps].slice(-MAX_POINTS),
          };
        }
        return next;
      });
    });

    return () => {
      clearTimeout(timer);
      es.close();
    };
  }, []);

  /** Seed history from /api/interfaces so graphs aren't empty on page load. */
  function seed(initial: Record<string, Rate>) {
    setRates((prev) => {
      const next = { ...initial };
      for (const [k, v] of Object.entries(prev)) if (v.rx_hist.length >= (initial[k]?.rx_hist.length ?? 0)) next[k] = v;
      return next;
    });
  }

  return { connected, rates, lastTick, seed };
}
