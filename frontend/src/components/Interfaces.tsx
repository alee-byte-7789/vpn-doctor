import { ArrowDownIcon, ArrowUpIcon, CheckIcon } from "@heroicons/react/20/solid";
import type { HostIface, Rate } from "../types";
import { bytes, rate } from "../format";
import { Button, Dot, Empty, ErrorNote, Loading } from "./ui";
import { TrafficSpark } from "./TrafficSpark";

const KIND: Record<HostIface["kind"], string> = {
  vpn: "VPN", wifi: "Wi-Fi", ethernet: "Ethernet", loopback: "Loopback", virtual: "Virtual", other: "Other",
};

export function Interfaces({ items, rates, monitored, loading, error, showAll, onRetry, onMonitor }: {
  items: HostIface[] | null;
  rates: Record<string, Rate>;
  monitored: Set<string>;
  loading: boolean;
  error: string | null;
  showAll: boolean;
  onRetry: () => void;
  onMonitor: (i: HostIface) => void;
}) {
  if (error && !items) return <ErrorNote message={error} onRetry={onRetry} />;
  if (loading && !items) return <div className="group-box"><Loading label="Reading network adapters…" /></div>;
  const list = (items ?? []).filter((i) => showAll || (i.kind !== "virtual" && i.kind !== "loopback"));
  if (!list.length) return <div className="group-box"><Empty title="No network adapters found" /></div>;

  return (
    <ul className="group-box overflow-hidden">
      {list.map((i) => {
        const r = rates[i.name];
        return (
          <li key={i.name} className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b hairline px-4 py-3 last:border-b-0">
            <div className="flex min-w-[220px] flex-1 items-center gap-3">
              <Dot className={i.up ? "bg-sage" : "bg-dim"} />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="truncate text-[13px] font-semibold text-parch">{i.name}</span>
                  <span className={`rounded-full px-2 py-px text-[10.5px] ${i.kind === "vpn" ? "glass text-brass" : "text-sage"}`}>
                    {i.kind === "vpn" ? i.vpn_brand ?? "VPN" : KIND[i.kind]}
                  </span>
                </div>
                <p className="mt-0.5 truncate text-[11.5px] text-dim" title={i.description}>
                  {i.addresses[0] ? <span className="font-mono text-sage">{i.addresses[0]}</span> : (i.up ? "No address" : "Not connected")}
                  {i.link_speed && i.up ? ` · ${i.link_speed}` : ""}
                </p>
              </div>
            </div>
            <div className="tabular w-[92px] text-[12px]">
              <div className="flex items-center gap-1 text-parch"><ArrowDownIcon className="size-3 text-sage" aria-label="download" />{rate(r?.rx_bps)}</div>
              <div className="text-[11px] text-dim">{bytes(i.rx_bytes)}</div>
            </div>
            <div className="tabular w-[92px] text-[12px]">
              <div className="flex items-center gap-1 text-brass"><ArrowUpIcon className="size-3" aria-label="upload" />{rate(r?.tx_bps)}</div>
              <div className="text-[11px] text-dim">{bytes(i.tx_bytes)}</div>
            </div>
            <TrafficSpark rx={r?.rx_hist ?? []} tx={r?.tx_hist ?? []} width={120} height={26} />
            <div className="w-[96px] text-right">
              {monitored.has(i.name) ? (
                <span className="inline-flex items-center gap-1 text-[11.5px] text-sage"><CheckIcon className="size-3.5" aria-hidden />Monitored</span>
              ) : i.kind === "vpn" ? (
                <Button onClick={() => onMonitor(i)}>Monitor</Button>
              ) : null}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
