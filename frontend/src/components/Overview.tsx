import type { Summary } from "../types";
import { ago } from "../format";

/** A row of tick marks, one per client, filled for the ones counted. */
function Ticks({ filled, total, color }: { filled: number; total: number; color: string }) {
  const n = Math.max(total, 1);
  return (
    <div className="mt-2 flex gap-[3px]" aria-hidden>
      {Array.from({ length: n }, (_, i) => (
        <span key={i} className={`h-2 flex-1 rounded-[1px] ${i < filled ? color : "bg-fern/45"}`} />
      ))}
    </div>
  );
}

function Readout({ label, value, total, color, tick }: {
  label: string; value: number; total: number; color: string; tick: string;
}) {
  return (
    <div className="px-5 py-3">
      <div className="flex items-baseline justify-between gap-3">
        <dt className="text-sm text-sage">{label}</dt>
        <dd className="font-display tabular text-[34px] font-semibold leading-none">
          <span className={color}>{String(value).padStart(2, "0")}</span>
          <span className="ml-1 text-lg text-dim">/{String(total).padStart(2, "0")}</span>
        </dd>
      </div>
      <Ticks filled={value} total={total} color={tick} />
    </div>
  );
}

/** Fleet readout: the four overview counts as instrument gauges. */
export function Overview({ summary }: { summary: Summary }) {
  const { total, connected, disconnected, with_issues } = summary;
  return (
    <div>
      <dl className="divide-y divide-fern/60">
        <div className="flex items-baseline justify-between px-5 py-3.5">
          <dt className="text-sm text-sage">VPN clients monitored</dt>
          <dd className="font-display tabular text-[34px] font-semibold leading-none text-parch">{String(total).padStart(2, "0")}</dd>
        </div>
        <Readout label="Connected" value={connected} total={total} color="text-sage" tick="bg-sage" />
        <Readout label="Disconnected" value={disconnected} total={total} color={disconnected ? "text-rust" : "text-parch"} tick="bg-rust" />
        <Readout label="With detected issues" value={with_issues} total={total} color={with_issues ? "text-brass" : "text-parch"} tick="bg-brass" />
      </dl>
      <dl className="grid grid-cols-3 border-t border-fern/60 text-center">
        {[
          ["Avg latency", summary.avg_latency_ms != null ? `${summary.avg_latency_ms.toFixed(0)} ms` : "—", "text-parch"],
          ["Drops, 24h", String(summary.unexpected_disconnects_24h), summary.unexpected_disconnects_24h ? "text-rust" : "text-parch"],
          ["Last sweep", ago(summary.last_sweep_at), "text-parch"],
        ].map(([k, v, c], i) => (
          <div key={k} className={`px-2 py-3 ${i ? "border-l border-fern/60" : ""}`}>
            <dt className="text-xs text-sage">{k}</dt>
            <dd className={`tabular mt-0.5 font-mono text-[13px] ${c}`}>{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
