/** Live throughput trace: download filled in parchment, upload as a brass line. */
export function TrafficSpark({ rx, tx, width = 140, height = 30 }: {
  rx: number[]; tx: number[]; width?: number; height?: number;
}) {
  const n = Math.max(rx.length, tx.length);
  if (n < 2) return <span style={{ width, height }} className="inline-block" aria-hidden />;
  const max = Math.max(1024, ...rx, ...tx); // floor at 1 KB/s so idle links stay flat
  const x = (i: number, len: number) => (i / Math.max(len - 1, 1)) * width;
  const y = (v: number) => height - 1 - (v / max) * (height - 3);
  const line = (arr: number[]) => arr.map((v, i) => `${i ? "L" : "M"}${x(i, arr.length).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const area = rx.length > 1 ? `${line(rx)}L${width},${height}L0,${height}Z` : "";
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img"
         aria-label="Live download and upload throughput" className="overflow-visible">
      <line x1={0} x2={width} y1={height - 0.5} y2={height - 0.5} stroke="var(--color-fern)" strokeOpacity={0.6} />
      {area && <path d={area} fill="var(--color-parch)" fillOpacity={0.1} />}
      {rx.length > 1 && <path d={line(rx)} fill="none" stroke="var(--color-parch)" strokeWidth={1.2} strokeLinejoin="round" />}
      {tx.length > 1 && <path d={line(tx)} fill="none" stroke="var(--color-brass)" strokeWidth={1.2} strokeLinejoin="round" />}
    </svg>
  );
}
