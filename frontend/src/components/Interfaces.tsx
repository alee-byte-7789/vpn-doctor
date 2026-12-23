import { ArrowDownIcon, ArrowUpIcon, EyeIcon } from "@heroicons/react/20/solid";
import type { HostIface, Rate } from "../types";
import { bytes, rate } from "../format";
import { Empty, ErrorNote, Loading } from "./ui";
import { TrafficSpark } from "./TrafficSpark";

const KIND_LABEL: Record<HostIface["kind"], string> = {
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
  if (error && !items) return <div className="p-5"><ErrorNote message={error} onRetry={onRetry} /></div>;
  if (loading && !items) return <Loading label="Reading network adapters…" />;
  const list = (items ?? []).filter((i) => showAll || (i.kind !== "virtual" && i.kind !== "loopback"));
  if (!list.length) return <Empty title="No network adapters found">The backend could not read this host's adapters.</Empty>;

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[880px] text-sm">
        <thead>
          <tr className="border-b border-fern/70 text-left text-[13px] text-sage">
            <th scope="col" className="py-2.5 pl-5 pr-3 font-medium">Adapter</th>
            <th scope="col" className="px-3 py-2.5 font-medium">Type</th>
            <th scope="col" className="px-3 py-2.5 font-medium">Address</th>
            <th scope="col" className="px-3 py-2.5 font-medium">Download</th>
            <th scope="col" className="px-3 py-2.5 font-medium">Upload</th>
            <th scope="col" className="px-3 py-2.5 font-medium">Last 2 minutes</th>
            <th scope="col" className="py-2.5 pl-3 pr-5 text-right font-medium"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {list.map((i) => {
            const r = rates[i.name];
            const isMonitored = monitored.has(i.name);
            return (
              <tr key={i.name} className={`border-b border-fern/35 last:border-0 ${i.kind === "vpn" ? "bg-fern/15" : ""}`}>
                <td className="py-3 pl-5 pr-3">
                  <div className="flex items-center gap-2.5">
                    <span className={`size-2 shrink-0 rounded-full ${i.up ? "bg-sage" : "bg-dim"}`} aria-hidden />
                    <span className="font-display text-[16px] font-semibold text-parch">{i.name}</span>
                    <span className="sr-only">{i.up ? "up" : "down"}</span>
                  </div>
                  <p className="mt-0.5 max-w-[320px] truncate pl-[18px] text-xs text-dim" title={i.description}>{i.description || "—"}</p>
                </td>
                <td className="px-3 py-3">
                  {i.kind === "vpn" ? (
                    <span className="rounded-[3px] bg-brass px-1.5 py-0.5 text-[11px] font-semibold text-void">{i.vpn_brand ?? "VPN"}</span>
                  ) : (
                    <span className="text-xs text-sage">{KIND_LABEL[i.kind]}</span>
                  )}
                  {i.link_speed && i.up && <p className="mt-1 font-mono text-[11px] text-dim">{i.link_speed}</p>}
                </td>
                <td className="whitespace-nowrap px-3 py-3 font-mono text-xs text-parch">
                  {i.addresses.length ? i.addresses.slice(0, 2).map((a) => <div key={a}>{a}</div>) : <span className="text-dim">—</span>}
                </td>
                <td className="tabular whitespace-nowrap px-3 py-3 font-mono text-xs">
                  <span className="inline-flex items-center gap-1 text-parch"><ArrowDownIcon className="size-3.5" aria-hidden />{rate(r?.rx_bps)}</span>
                  <p className="mt-0.5 text-dim">{bytes(i.rx_bytes)} total</p>
                </td>
                <td className="tabular whitespace-nowrap px-3 py-3 font-mono text-xs">
                  <span className="inline-flex items-center gap-1 text-brass"><ArrowUpIcon className="size-3.5" aria-hidden />{rate(r?.tx_bps)}</span>
                  <p className="mt-0.5 text-dim">{bytes(i.tx_bytes)} total</p>
                </td>
                <td className="px-3 py-3"><TrafficSpark rx={r?.rx_hist ?? []} tx={r?.tx_hist ?? []} /></td>
                <td className="py-3 pl-3 pr-5 text-right">
                  {isMonitored ? (
                    <span className="inline-flex items-center gap-1 text-xs text-sage"><EyeIcon className="size-4" aria-hidden />Monitored</span>
                  ) : i.kind === "vpn" ? (
                    <button onClick={() => onMonitor(i)}
                            className="rounded-[4px] border border-fern px-2.5 py-1 text-xs text-parch hover:border-sage hover:bg-fern/30">
                      Monitor
                    </button>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
