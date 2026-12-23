import type { Client } from "../types";

const W = 880;
const H = 380;
const CX = W / 2;
const CY = H / 2 + 6;
const RX = 300;
const RY = 135;
const PLATE_W = 156;

const HEALTH_STROKE: Record<string, string> = {
  healthy: "var(--color-sage)",
  warning: "var(--color-brass)",
  critical: "var(--color-rust)",
  unknown: "var(--color-dim)",
};

function linkStyle(c: Client) {
  if (c.desired_state === "down") return { color: "var(--color-dim)", broken: false, live: false };
  if (c.status === "connected") return { color: "var(--color-sage)", broken: false, live: true };
  if (c.status === "disconnected") return { color: "var(--color-rust)", broken: true, live: false };
  return { color: "var(--color-dim)", broken: false, live: false };
}

/** Star map of the fleet: the monitor host in the middle, one link per tunnel.
 *  Solid link = real tunnel, dashed = simulated. Broken red link = tunnel down. */
export function Topology({ clients, selectedId, onSelect }: {
  clients: Client[]; selectedId: string | null; onSelect: (id: string) => void;
}) {
  const n = clients.length;
  const nodes = clients.map((c, i) => {
    const a = -Math.PI / 2 + (i / Math.max(n, 1)) * Math.PI * 2 + (n % 2 ? 0 : Math.PI / n);
    return { c, x: CX + RX * Math.cos(a), y: CY + RY * Math.sin(a), cos: Math.cos(a), sin: Math.sin(a) };
  });

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="group" aria-label="Tunnel topology">
      {/* range rings */}
      {[0.45, 0.75, 1].map((k) => (
        <ellipse key={k} cx={CX} cy={CY} rx={RX * k} ry={RY * k} fill="none"
                 stroke="var(--color-fern)" strokeOpacity={k === 1 ? 0.55 : 0.3} strokeDasharray={k === 1 ? "none" : "2 6"} />
      ))}

      {nodes.map(({ c, x, y }) => {
        const s = linkStyle(c);
        const sim = c.mode === "simulated";
        const dash = sim ? "6 5" : undefined;
        // start the link at the edge of the host plate
        const dx = x - CX, dy = y - CY;
        const t0 = Math.min(Math.abs(PLATE_W / 2 / (dx || 1e-6)), Math.abs(22 / (dy || 1e-6)));
        const sx = CX + dx * t0, sy = CY + dy * t0;
        const ex = x - dx * (11 / Math.hypot(dx, dy)), ey = y - dy * (11 / Math.hypot(dx, dy));
        const mx = (sx + ex) / 2, my = (sy + ey) / 2;
        return (
          <g key={`l-${c.id}`}>
            {s.broken ? (
              <>
                <line x1={sx} y1={sy} x2={sx + (ex - sx) * 0.44} y2={sy + (ey - sy) * 0.44} stroke={s.color} strokeWidth={1.6} strokeDasharray={dash} />
                <line x1={sx + (ex - sx) * 0.56} y1={sy + (ey - sy) * 0.56} x2={ex} y2={ey} stroke={s.color} strokeOpacity={0.45} strokeWidth={1.6} strokeDasharray={dash} />
                <path d={`M${mx - 5},${my - 5}L${mx + 5},${my + 5}M${mx + 5},${my - 5}L${mx - 5},${my + 5}`} stroke={s.color} strokeWidth={2} />
              </>
            ) : (
              <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={s.color} strokeWidth={1.6} strokeDasharray={dash ?? (c.desired_state === "down" ? "2 4" : undefined)} />
            )}
            {s.live && (
              <line x1={sx} y1={sy} x2={ex} y2={ey} stroke="var(--color-parch)" strokeWidth={2.6} strokeLinecap="round" className="link-pulse" />
            )}
          </g>
        );
      })}

      {/* monitor host plate */}
      <g>
        <rect x={CX - PLATE_W / 2} y={CY - 22} width={PLATE_W} height={44} rx={4} fill="var(--color-moss)" stroke="var(--color-brass)" />
        <path d={`M${CX - 66},${CY + 1}h9l5-12 8 22 5-10h9`} fill="none" stroke="var(--color-parch)" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
        <text x={CX + 24} y={CY + 5} textAnchor="middle" fill="var(--color-parch)" fontFamily="var(--font-display)" fontWeight={700} fontSize={15} letterSpacing={0.5}>MONITOR</text>
      </g>

      {nodes.map(({ c, x, y, cos, sin }) => {
        const selected = c.id === selectedId;
        const side = Math.abs(cos) < 0.25 ? "middle" : cos > 0 ? "start" : "end";
        const lx = side === "middle" ? x : x + (cos > 0 ? 16 : -16);
        const ly = side === "middle" ? y + (sin < 0 ? -36 : 30) : y - 2;
        const sub = c.desired_state === "down" ? "stopped"
          : c.status === "connected" ? (c.last_latency_ms != null ? `${c.last_latency_ms.toFixed(0)} ms` : "up")
          : c.status === "disconnected" ? "down" : "—";
        return (
          <g key={`n-${c.id}`} role="button" tabIndex={0} aria-label={`${c.name}: ${c.status}`} aria-pressed={selected}
             onClick={() => onSelect(c.id)}
             onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(c.id); } }}
             className="cursor-pointer outline-none [&:focus-visible>circle:first-child]:stroke-parch">
            <circle cx={x} cy={y} r={selected ? 15 : 13} fill="transparent" stroke={selected ? "var(--color-parch)" : "transparent"} strokeWidth={1.2} />
            <circle cx={x} cy={y} r={8} fill="var(--color-void)" stroke={HEALTH_STROKE[c.health]} strokeWidth={2}
                    strokeDasharray={c.mode === "simulated" ? "3 2" : undefined} />
            <circle cx={x} cy={y} r={3.2} fill={HEALTH_STROKE[c.health]} />
            <text x={lx} y={ly} textAnchor={side} fill={selected ? "var(--color-parch)" : "#cdbd9b"}
                  fontFamily="var(--font-display)" fontWeight={600} fontSize={15}>
              {c.name.length > 26 ? c.name.slice(0, 25) + "…" : c.name}
            </text>
            <text x={lx} y={ly + 15} textAnchor={side} fill={c.status === "disconnected" && c.desired_state === "up" ? "var(--color-rust)" : "var(--color-sage)"}
                  fontFamily="var(--font-mono)" fontSize={11}>
              {sub}{c.mode === "simulated" ? " · sim" : ""}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function TopologyLegend({ showSim = false }: { showSim?: boolean }) {
  const item = "flex items-center gap-2";
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-sage">
      <li className={item}><svg width="26" height="6" aria-hidden><line x1="0" y1="3" x2="26" y2="3" stroke="var(--color-sage)" strokeWidth="1.6" /></svg>Tunnel up</li>
      {showSim && <li className={item}><svg width="26" height="6" aria-hidden><line x1="0" y1="3" x2="26" y2="3" stroke="var(--color-sage)" strokeWidth="1.6" strokeDasharray="6 5" /></svg>Simulated</li>}
      <li className={item}><svg width="26" height="8" aria-hidden><line x1="0" y1="4" x2="10" y2="4" stroke="var(--color-rust)" strokeWidth="1.6" /><path d="M11,1L15,7M15,1L11,7" stroke="var(--color-rust)" strokeWidth="1.6" /><line x1="16" y1="4" x2="26" y2="4" stroke="var(--color-rust)" strokeOpacity=".45" strokeWidth="1.6" /></svg>Down</li>
      <li className={item}><svg width="26" height="6" aria-hidden><line x1="0" y1="3" x2="26" y2="3" stroke="var(--color-dim)" strokeWidth="1.6" strokeDasharray="2 4" /></svg>Stopped</li>
    </ul>
  );
}
