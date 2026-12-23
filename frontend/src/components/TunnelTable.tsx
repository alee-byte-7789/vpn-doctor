import { ArrowDownIcon, ArrowPathIcon, ArrowUpIcon, PencilSquareIcon, PlayIcon, PowerIcon, TrashIcon } from "@heroicons/react/20/solid";
import type { Client, Rate } from "../types";
import { ago, duration, endpoint, rate } from "../format";
import { HEALTH_TEXT, HEALTH_WORD, IconButton, Lamp, SimTag } from "./ui";
import { Sparkline } from "./Sparkline";

interface Props {
  clients: Client[];
  selectedId: string | null;
  busy: Record<string, string | undefined>;
  latencyWarn: number;
  rates: Record<string, Rate>;
  onSelect: (id: string) => void;
  onCheck: (c: Client) => void;
  onToggle: (c: Client) => void;
  onEdit: (c: Client) => void;
  onDelete: (c: Client) => void;
}

const TH = "px-3 py-2.5 text-left text-[13px] font-medium text-sage";

export function TunnelTable({ clients, selectedId, busy, latencyWarn, rates, onSelect, onCheck, onToggle, onEdit, onDelete }: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[1000px] text-sm">
        <thead>
          <tr className="border-b border-fern/70">
            <th scope="col" className={`${TH} pl-5`}>Client</th>
            <th scope="col" className={TH}>Tunnel status</th>
            <th scope="col" className={TH}>Endpoint</th>
            <th scope="col" className={TH}>Latency</th>
            <th scope="col" className={TH}>Live traffic</th>
            <th scope="col" className={TH}>Last checked</th>
            <th scope="col" className={`${TH} pr-5 text-right`}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {clients.map((c) => {
            const selected = c.id === selectedId;
            const action = busy[c.id];
            const up = c.desired_state === "up";
            const sim = c.mode === "simulated";
            return (
              <tr
                key={c.id}
                onClick={() => onSelect(c.id)}
                aria-selected={selected}
                className={`cursor-pointer border-b border-fern/40 last:border-0 transition-colors ${selected ? "bg-fern/35" : "hover:bg-fern/15"}`}
              >
                <td className={`py-3 pl-5 pr-3 ${selected ? "shadow-[inset_3px_0_0_var(--color-parch)]" : ""} ${sim ? "hatch-soft" : ""}`}>
                  <button className="text-left font-display text-[17px] font-semibold leading-tight text-parch" onClick={(e) => { e.stopPropagation(); onSelect(c.id); }}>
                    {c.name}
                  </button>
                  <div className="mt-1 flex items-center gap-2 text-xs text-sage">
                    <span>{{ wireguard: "WireGuard", openvpn: "OpenVPN", other: "VPN app" }[c.vpn_type]}</span>
                    <span className="font-mono text-dim">{c.interface}</span>
                    {sim ? <SimTag compact /> : c.auto_discovered ? <span className="text-[11px] text-dim">auto-detected</span> : null}
                  </div>
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-2.5">
                    <Lamp health={c.health} live={c.status === "connected"} />
                    <span className="text-parch">{c.status === "unknown" ? "Not checked" : c.status === "connected" ? "Connected" : "Disconnected"}</span>
                  </div>
                  <div className="mt-1 flex items-center gap-2 pl-5 text-xs">
                    <span className={HEALTH_TEXT[c.health]}>{HEALTH_WORD[c.health]}</span>
                    <span className="text-dim">
                      {c.status === "connected" ? `up ${duration(c.uptime_seconds)}` : !up ? "stopped by operator" : ""}
                    </span>
                  </div>
                </td>
                <td className="whitespace-nowrap px-3 py-3 font-mono text-xs">
                  <div className="text-parch">{endpoint(c.endpoint_host, c.endpoint_port)}</div>
                  <div className="mt-1 text-dim">local {c.local_address ?? "—"}</div>
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-3">
                    <span className={`tabular w-14 font-mono text-xs ${c.last_latency_ms == null ? "text-dim" : c.last_latency_ms > latencyWarn ? "text-brass" : "text-parch"}`}>
                      {c.last_latency_ms != null ? `${c.last_latency_ms.toFixed(0)} ms` : "—"}
                    </span>
                    <Sparkline points={c.latency_trend} warnAt={latencyWarn} />
                  </div>
                </td>
                <td className="tabular whitespace-nowrap px-3 py-3 font-mono text-xs">
                  {rates[c.interface] ? (
                    <>
                      <div className="flex items-center gap-1 text-parch"><ArrowDownIcon className="size-3.5" aria-label="download" />{rate(rates[c.interface].rx_bps)}</div>
                      <div className="mt-0.5 flex items-center gap-1 text-brass"><ArrowUpIcon className="size-3.5" aria-label="upload" />{rate(rates[c.interface].tx_bps)}</div>
                    </>
                  ) : <span className="text-dim">—</span>}
                </td>
                <td className="px-3 py-3 text-xs text-sage">{ago(c.last_checked_at)}</td>
                <td className="py-3 pl-3 pr-5" onClick={(e) => e.stopPropagation()}>
                  <div className="flex justify-end gap-0.5">
                    <IconButton label={`Run health check for ${c.name}`} onClick={() => onCheck(c)} disabled={!!action}>
                      <ArrowPathIcon className={`size-4 ${action === "check" ? "animate-spin text-parch" : ""}`} />
                    </IconButton>
                    <IconButton label={up ? `Disconnect ${c.name}` : `Connect ${c.name}`} onClick={() => onToggle(c)} disabled={!!action}>
                      {up ? <PowerIcon className={`size-4 ${action === "toggle" ? "animate-pulse" : ""}`} />
                          : <PlayIcon className={`size-4 ${action === "toggle" ? "animate-pulse" : ""}`} />}
                    </IconButton>
                    <IconButton label={`Edit ${c.name}`} onClick={() => onEdit(c)} disabled={!!action}>
                      <PencilSquareIcon className="size-4" />
                    </IconButton>
                    <IconButton label={`Delete ${c.name}`} onClick={() => onDelete(c)} disabled={!!action}>
                      <TrashIcon className="size-4" />
                    </IconButton>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
