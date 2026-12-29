import type { Client } from "../types";
import { duration } from "../format";
import { Dot, HEALTH_BG, HEALTH_TEXT, HEALTH_WORD, SimTag } from "./ui";
import { Sparkline } from "./Sparkline";

const TYPE: Record<Client["vpn_type"], string> = { wireguard: "WireGuard", openvpn: "OpenVPN", other: "VPN app" };

/** Source list of tunnels: the left column of the Tunnels view. */
export function TunnelTable({ clients, selectedId, latencyWarn, onSelect }: {
  clients: Client[]; selectedId: string | null; latencyWarn: number; onSelect: (id: string) => void;
}) {
  return (
    <ul className="group-box overflow-hidden">
      {clients.map((c) => {
        const selected = c.id === selectedId;
        const state = c.desired_state === "down" ? "Stopped"
          : c.status === "connected" ? `Up ${duration(c.uptime_seconds)}`
          : c.status === "disconnected" ? "Disconnected" : "Not checked";
        return (
          <li key={c.id} className="border-b hairline last:border-b-0">
            <button
              onClick={() => onSelect(c.id)}
              aria-current={selected}
              className={`flex w-full items-center gap-3 px-4 py-3 text-left transition-colors ${selected ? "bg-brass/[0.16]" : "hover:bg-parch/[0.04]"}`}
            >
              <Dot className={`${HEALTH_BG[c.health]} ${c.status === "connected" ? "breathe" : ""}`} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-semibold text-parch">{c.name}</span>
                <span className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-sage">
                  <span>{TYPE[c.vpn_type]}</span>
                  <span className="text-dim">·</span>
                  <span className={c.status === "disconnected" && c.desired_state === "up" ? "text-rust" : ""}>{state}</span>
                  {c.mode === "simulated" && <SimTag />}
                </span>
              </span>
              <span className="flex shrink-0 flex-col items-end gap-1">
                <span className={`tabular text-[12px] ${c.last_latency_ms != null && c.last_latency_ms > latencyWarn ? "text-brass" : "text-parch/80"}`}>
                  {c.last_latency_ms != null ? `${c.last_latency_ms.toFixed(0)} ms` : "—"}
                </span>
                <Sparkline points={c.latency_trend} warnAt={latencyWarn} width={64} height={16} />
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export function healthWord(c: Client) {
  return <span className={HEALTH_TEXT[c.health]}>{HEALTH_WORD[c.health]}</span>;
}
