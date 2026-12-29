import type { Summary } from "../types";
import { ago } from "../format";

function Stat({ label, value, tone = "text-parch", note }: { label: string; value: string; tone?: string; note?: string }) {
  return (
    <div className="min-w-0 px-5 py-4">
      <dt className="text-[12px] text-sage">{label}</dt>
      <dd className={`tabular mt-1 font-display text-[28px] font-light leading-none ${tone}`}>{value}</dd>
      {note && <p className="mt-1.5 text-[11.5px] text-dim">{note}</p>}
    </div>
  );
}

/** The four overview counts in one inset group, separated by hairlines. */
export function Overview({ summary }: { summary: Summary }) {
  const { total, connected, disconnected, with_issues } = summary;
  return (
    <dl className="group-box grid grid-cols-2 divide-x divide-y divide-fern/40 overflow-hidden md:grid-cols-4 md:divide-y-0">
      <Stat label="VPN clients" value={String(total)} note={`last check ${ago(summary.last_sweep_at)}`} />
      <Stat label="Connected" value={String(connected)} tone={connected ? "text-sage" : "text-parch"}
            note={summary.avg_latency_ms != null ? `avg ${summary.avg_latency_ms.toFixed(0)} ms` : "no latency yet"} />
      <Stat label="Disconnected" value={String(disconnected)} tone={disconnected ? "text-rust" : "text-parch"}
            note={`${summary.unexpected_disconnects_24h} unexpected drop${summary.unexpected_disconnects_24h === 1 ? "" : "s"} today`} />
      <Stat label="With issues" value={String(with_issues)} tone={with_issues ? "text-brass" : "text-parch"}
            note={`${summary.events_24h} events in 24 h`} />
    </dl>
  );
}
