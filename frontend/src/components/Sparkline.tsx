/** Latency trace for the last N health checks. Gaps (no reply) are drawn as
 *  red ticks on the baseline so drops are visible at a glance. */
export function Sparkline({ points, warnAt = 150, width = 112, height = 28 }: {
  points: (number | null)[]; warnAt?: number; width?: number; height?: number;
}) {
  if (points.length < 2) {
    return <span className="text-xs text-dim">collecting…</span>;
  }
  const vals = points.filter((p): p is number => p != null);
  const max = Math.max(warnAt * 1.15, ...vals);
  const step = width / (points.length - 1);
  const y = (v: number) => height - 2 - (v / max) * (height - 4);

  const segments: string[] = [];
  let cur = "";
  points.forEach((p, i) => {
    if (p == null) {
      if (cur) segments.push(cur);
      cur = "";
    } else {
      cur += `${cur ? "L" : "M"}${(i * step).toFixed(1)},${y(p).toFixed(1)}`;
    }
  });
  if (cur) segments.push(cur);
  const last = points[points.length - 1];
  const stroke = last == null ? "var(--color-rust)" : last > warnAt ? "var(--color-brass)" : "var(--color-sage)";

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img"
         aria-label={`Latency over last ${points.length} checks`} className="overflow-visible">
      <line x1={0} x2={width} y1={y(warnAt)} y2={y(warnAt)} stroke="var(--color-brass)" strokeOpacity={0.25} strokeDasharray="2 3" />
      {segments.map((d, i) => (
        <path key={i} d={d} fill="none" stroke={stroke} strokeWidth={1.6} strokeLinejoin="round"
              className="trace-draw" style={{ ["--len" as string]: width * 2 }} />
      ))}
      {points.map((p, i) => p == null && (
        <line key={`g${i}`} x1={i * step} x2={i * step} y1={height - 5} y2={height} stroke="var(--color-rust)" strokeWidth={1.5} />
      ))}
      {last != null && <circle cx={width} cy={y(last)} r={2.4} fill={stroke} />}
    </svg>
  );
}
