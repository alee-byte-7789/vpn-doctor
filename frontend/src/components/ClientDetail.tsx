import { ArrowDownIcon, ArrowPathIcon, ArrowUpIcon, ExclamationTriangleIcon, InformationCircleIcon, PencilIcon, PlayIcon, PowerIcon, TrashIcon, XCircleIcon } from "@heroicons/react/20/solid";
import type { CheckResult, Client, Finding, Rate, Run } from "../types";
import { ago, duration, endpoint, rate } from "../format";
import { CHECK_BG, CHECK_TEXT, Dot, Empty, ErrorNote, Group, HEALTH_WORD, IconButton, Loading, StatusPill } from "./ui";

const TYPE: Record<Client["vpn_type"], string> = { wireguard: "WireGuard", openvpn: "OpenVPN", other: "VPN app" };

function reading(r: CheckResult): string {
  if (r.status === "skip") return "Skipped";
  if (r.value == null) return { pass: "OK", warn: "Warning", fail: "Failed", skip: "Skipped" }[r.status];
  if (r.unit === "ms") return `${r.value.toFixed(0)} ms`;
  if (r.unit === "%") return `${r.value.toFixed(1)} %`;
  if (r.unit === "s") return `${r.value} s`;
  if (r.key === "config") return r.value === 0 ? "Valid" : `${r.value} errors`;
  if (r.key === "stability") return `${r.value} drop${r.value === 1 ? "" : "s"}`;
  return String(r.value);
}

function codeify(text: string): string {
  const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return esc.replace(/`([^`]+)`/g, '<code class="rounded-md bg-void/70 px-1 py-px font-mono text-[11.5px] text-parch">$1</code>');
}

const SEV = {
  critical: { Icon: XCircleIcon, color: "text-rust" },
  warning: { Icon: ExclamationTriangleIcon, color: "text-brass" },
  info: { Icon: InformationCircleIcon, color: "text-sage" },
} as const;

function Metric({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0 px-4 py-3">
      <dt className="text-[11.5px] text-sage">{label}</dt>
      <dd className="tabular mt-1 text-[17px] font-light text-parch">{children}</dd>
    </div>
  );
}

export function ClientDetail({ client, run, rates, busy, loading, error, onRetry, onCheck, onToggle, onEdit, onDelete }: {
  client: Client; run: Run | null; rates: Record<string, Rate>; busy?: string; loading: boolean; error: string | null;
  onRetry: () => void; onCheck: () => void; onToggle: () => void; onEdit: () => void; onDelete: () => void;
}) {
  const up = client.desired_state === "up";
  const r = rates[client.interface];
  const loss = run?.results.find((x) => x.key === "packet_loss");
  return (
    <div className="view-in space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="truncate font-display text-[20px] font-semibold text-parch">{client.name}</h2>
          <p className="mt-0.5 text-[12px] text-sage">
            {TYPE[client.vpn_type]} · <span className="font-mono text-[11.5px]">{client.interface}</span>
            {client.endpoint_host && <> · <span className="font-mono text-[11.5px]">{endpoint(client.endpoint_host, client.endpoint_port)}</span></>}
            {run && <> · checked {ago(run.started_at)}</>}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          {run && <StatusPill health={run.overall}>{HEALTH_WORD[run.overall]}</StatusPill>}
          <IconButton label="Run health check" onClick={onCheck} disabled={!!busy}>
            <ArrowPathIcon className={`size-3.5 ${busy === "check" ? "animate-spin" : ""}`} />
          </IconButton>
          <IconButton label={up ? "Disconnect" : "Connect"} onClick={onToggle} disabled={!!busy}>
            {up ? <PowerIcon className="size-3.5" /> : <PlayIcon className="size-3.5" />}
          </IconButton>
          <IconButton label="Edit tunnel" onClick={onEdit} disabled={!!busy}><PencilIcon className="size-3.5" /></IconButton>
          <IconButton label="Stop monitoring" onClick={onDelete} disabled={!!busy}><TrashIcon className="size-3.5" /></IconButton>
        </div>
      </header>

      <dl className="group-box grid grid-cols-2 divide-x divide-fern/40 overflow-hidden sm:grid-cols-4">
        <Metric label="Uptime">{client.status === "connected" ? duration(client.uptime_seconds) : "—"}</Metric>
        <Metric label="Latency">{client.last_latency_ms != null ? `${client.last_latency_ms.toFixed(0)} ms` : "—"}</Metric>
        <Metric label="Packet loss">{loss && loss.value != null ? `${loss.value.toFixed(1)} %` : "—"}</Metric>
        <Metric label="Traffic">
          {r ? (
            <span className="flex items-center gap-2 text-[14px]">
              <span className="flex items-center gap-0.5"><ArrowDownIcon className="size-3.5 text-sage" aria-label="download" />{rate(r.rx_bps)}</span>
              <span className="flex items-center gap-0.5 text-brass"><ArrowUpIcon className="size-3.5" aria-label="upload" />{rate(r.tx_bps)}</span>
            </span>
          ) : "—"}
        </Metric>
      </dl>

      {error && !run ? <ErrorNote message={error} onRetry={onRetry} />
        : loading && !run ? <Loading label="Loading health checks…" />
        : !run ? <div className="group-box"><Empty title="No health checks yet">Run a check to see results.</Empty></div>
        : (
          <div className="grid gap-6 xl:grid-cols-2">
            <Group title="Health checks">
              {run.results.map((c) => (
                <div key={c.key} className="flex items-start gap-3 border-b hairline px-4 py-2.5 last:border-b-0">
                  <Dot className={`mt-1.5 ${CHECK_BG[c.status]}`} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="text-[13px] text-parch">{c.name}</span>
                      <span className={`tabular shrink-0 text-[12.5px] ${CHECK_TEXT[c.status]}`}>{reading(c)}</span>
                    </div>
                    <p className="mt-0.5 break-words text-[11.5px] leading-snug text-sage/80">{c.message.replace(/^\[SIMULATED\]\s*/, "").replace(/`/g, "")}</p>
                  </div>
                </div>
              ))}
            </Group>
            <Group title="Diagnosis">
              {run.findings.map((f: Finding) => {
                const s = SEV[f.severity];
                return (
                  <div key={f.code + f.title} className="border-b hairline px-4 py-3 last:border-b-0">
                    <div className="flex items-start gap-2">
                      <s.Icon className={`mt-px size-4 shrink-0 ${s.color}`} aria-label={f.severity} />
                      <h4 className="text-[13px] font-semibold leading-snug text-parch">{f.title}</h4>
                    </div>
                    <p className="mt-1 pl-6 text-[12px] leading-relaxed text-sage">{f.explanation}</p>
                    {f.recommendations.length > 0 && (
                      <ol className="mt-1.5 space-y-1 pl-6 text-[12px] leading-relaxed text-parch/90">
                        {f.recommendations.map((rec, i) => (
                          <li key={rec} className="flex gap-2">
                            <span className="tabular text-dim">{i + 1}.</span>
                            <span dangerouslySetInnerHTML={{ __html: codeify(rec) }} />
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                );
              })}
            </Group>
          </div>
        )}
    </div>
  );
}
