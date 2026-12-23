import type { Client } from "../types";

const W = 880;
const H = 340;
const CX = W / 2;
const CY = H / 2;
const RX = 300;
const RY = 120;
const PLATE_W = 164;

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

/** The monitor in the middle, one link per tunnel. Solid = up, broken = down, dotted = stopped. */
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
      <ellipse cx={CX} cy={CY} rx={RX} ry={RY} fill="none" stroke="var(--color-fern)" strokeOpacity={0.45} strokeDasharray="2 6" />

      {nodes.map(({ c, x, y }) => {
        const s = linkStyle(c);
        const dash = c.mode === "simulated" ? "6 5" : c.desired_state === "down" ? "2 4" : undefined;
        const dx = x - CX, dy = y - CY;
        const t0 = Math.min(Math.abs(PLATE_W / 2 / (dx || 1e-6)), Math.abs(20 / (dy || 1e-6)));
        const sx = CX + dx * t0, sy = CY + dy * t0;
        const len = Math.hypot(dx, dy);
        const ex = x - dx * (10 / len), ey = y - dy * (10 / len);
        const mx = (sx + ex) / 2, my = (sy + ey) / 2;
        return (
          <g key={`l-${c.id}`}>
            {s.broken ? (
              <>
                <line x1={sx} y1={sy} x2={sx + (ex - sx) * 0.44} y2={sy + (ey - sy) * 0.44} stroke={s.color} strokeWidth={1.2} strokeDasharray={dash} />
                <line x1={sx + (ex - sx) * 0.56} y1={sy + (ey - sy) * 0.56} x2={ex} y2={ey} stroke={s.color} strokeOpacity={0.4} strokeWidth={1.2} strokeDasharray={dash} />
                <path d={`M${mx - 4},${my - 4}L${mx + 4},${my + 4}M${mx + 4},${my - 4}L${mx - 4},${my + 4}`} stroke={s.color} strokeWidth={1.6} strokeLinecap="round" />
              </>
            ) : (
              <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={s.color} strokeOpacity={0.8} strokeWidth={1.2} strokeDasharray={dash} />
            )}
            {s.live && <line x1={sx} y1={sy} x2={ex} y2={ey} stroke="var(--color-parch)" strokeWidth={2.2} strokeLinecap="round" className="link-pulse" />}
          </g>
        );
      })}

      <g>
        <rect x={CX - PLATE_W / 2} y={CY - 20} width={PLATE_W} height={40} rx={20} fill="rgb(217 199 163 / 0.07)" stroke="rgb(217 199 163 / 0.18)" />
        <path d={`M${CX - 60},${CY + 1}h7l4-9 6 17 4-8h7`} fill="none" stroke="var(--color-brass)" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" />
        <text x={CX + 24} y={CY + 4.5} textAnchor="middle" fill="var(--color-parch)" fontFamily="var(--font-sans)" fontWeight={600} fontSize={13}>This computer</text>
      </g>

      {nodes.map(({ c, x, y, cos, sin }) => {
        const selected = c.id === selectedId;
        const side = Math.abs(cos) < 0.25 ? "middle" : cos > 0 ? "start" : "end";
        const lx = side === "middle" ? x : x + (cos > 0 ? 16 : -16);
        const ly = side === "middle" ? y + (sin < 0 ? -38 : 28) : y - 1;
        const sub = c.desired_state === "down" ? "stopped"
          : c.status === "connected" ? (c.last_latency_ms != null ? `${c.last_latency_ms.toFixed(0)} ms` : "connected")
          : c.status === "disconnected" ? "down" : "—";
        return (
          <g key={`n-${c.id}`} role="button" tabIndex={0} aria-label={`${c.name}: ${c.status}`} aria-pressed={selected}
             onClick={() => onSelect(c.id)}
             onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(c.id); } }}
             className="cursor-pointer outline-none">
            {selected && <circle cx={x} cy={y} r={14} fill="rgb(176 141 87 / 0.14)" stroke="var(--color-brass)" strokeOpacity={0.6} />}
            <circle cx={x} cy={y} r={6.5} fill="var(--color-void)" stroke={HEALTH_STROKE[c.health]} strokeWidth={1.8} />
            <circle cx={x} cy={y} r={2.6} fill={HEALTH_STROKE[c.health]} />
            <text x={lx} y={ly} textAnchor={side} fill="var(--color-parch)" fontFamily="var(--font-sans)" fontWeight={600} fontSize={13}>
              {c.name.length > 30 ? c.name.slice(0, 29) + "…" : c.name}
            </text>
            <text x={lx} y={ly + 15} textAnchor={side}
                  fill={c.status === "disconnected" && c.desired_state === "up" ? "var(--color-rust)" : "var(--color-sage)"}
                  fontFamily="var(--font-sans)" fontSize={11.5}>
              {sub}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function TopologyLegend() {
  const item = "flex items-center gap-1.5";
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11.5px] text-sage">
      <li className={item}><svg width="20" height="6" aria-hidden><line x1="0" y1="3" x2="20" y2="3" stroke="var(--color-sage)" strokeWidth="1.4" /></svg>Up</li>
      <li className={item}><svg width="20" height="8" aria-hidden><line x1="0" y1="4" x2="7" y2="4" stroke="var(--color-rust)" strokeWidth="1.4" /><path d="M8,1.5L12,6.5M12,1.5L8,6.5" stroke="var(--color-rust)" strokeWidth="1.4" /><line x1="13" y1="4" x2="20" y2="4" stroke="var(--color-rust)" strokeOpacity=".4" strokeWidth="1.4" /></svg>Down</li>
      <li className={item}><svg width="20" height="6" aria-hidden><line x1="0" y1="3" x2="20" y2="3" stroke="var(--color-dim)" strokeWidth="1.4" strokeDasharray="2 4" /></svg>Stopped</li>
    </ul>
  );
}
