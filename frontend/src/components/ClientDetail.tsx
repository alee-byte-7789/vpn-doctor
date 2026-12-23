import { ExclamationTriangleIcon, InformationCircleIcon, NoSymbolIcon, XCircleIcon } from "@heroicons/react/20/solid";
import type { CheckResult, CheckStatus, Client, Finding, Run } from "../types";
import { ago, endpoint } from "../format";
import { CHECK_TEXT, Empty, ErrorNote, HEALTH_TEXT, HEALTH_WORD, Loading, SimTag } from "./ui";

const STATUS_WORD: Record<CheckStatus, string> = { pass: "Pass", warn: "Warn", fail: "Fail", skip: "Skipped" };
const STATUS_BAR: Record<CheckStatus, string> = { pass: "bg-sage", warn: "bg-brass", fail: "bg-rust", skip: "bg-fern" };

function reading(r: CheckResult): string {
  if (r.status === "skip") return "—";
  if (r.value == null) return STATUS_WORD[r.status];
  if (r.unit === "ms") return `${r.value.toFixed(0)} ms`;
  if (r.unit === "%") return `${r.value.toFixed(1)}%`;
  if (r.unit === "s") return `${r.value}s`;
  if (r.key === "config") return r.value === 0 ? "Valid" : `${r.value} err`;
  if (r.key === "stability") return `${r.value} drops`;
  return String(r.value);
}

function CheckCell({ r }: { r: CheckResult }) {
  const issues = (r.details.issues as { severity: string; message: string; line: number | null }[] | undefined) ?? [];
  return (
    <li className={`relative overflow-hidden rounded-[4px] border border-fern/70 bg-deep/70 p-3.5 ${r.source === "simulated" ? "hatch-soft" : ""}`}>
      <span className={`absolute inset-y-0 left-0 w-[3px] ${STATUS_BAR[r.status]}`} aria-hidden />
      <div className="flex items-start justify-between gap-2">
        <h4 className="text-[13px] text-sage">{r.name}</h4>
        {r.source === "simulated" ? <SimTag compact /> : (
          <span className="text-[11px] text-dim" title={r.source === "real" ? "Measured on the backend host" : "From stored connection history"}>
            {r.source === "real" ? "Live" : "History"}
          </span>
        )}
      </div>
      <p className={`font-display tabular mt-1 text-2xl font-semibold leading-none ${CHECK_TEXT[r.status]}`}>
        {r.status === "skip" ? <NoSymbolIcon className="inline size-5 text-dim" aria-label="Skipped" /> : reading(r)}
      </p>
      <p className="mt-2 break-words text-xs leading-relaxed text-parch/75">{r.message.replace(/^\[SIMULATED\]\s*/, "")}</p>
      {r.key === "config" && issues.length > 0 && (
        <ul className="mt-2 space-y-0.5 font-mono text-[11px]">
          {issues.map((i, n) => (
            <li key={n} className={i.severity === "error" ? "text-rust" : "text-brass"}>
              {i.line ? `L${i.line} ` : ""}{i.message}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

const SEV = {
  critical: { Icon: XCircleIcon, color: "text-rust", rule: "border-rust", label: "Critical" },
  warning: { Icon: ExclamationTriangleIcon, color: "text-brass", rule: "border-brass", label: "Warning" },
  info: { Icon: InformationCircleIcon, color: "text-sage", rule: "border-fern", label: "Note" },
} as const;

/** Escape text, then render `backticked` spans as code. */
function codeify(text: string): string {
  const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return esc.replace(/`([^`]+)`/g, '<code class="rounded-[3px] bg-void px-1 py-px font-mono text-[12px] text-parch">$1</code>');
}

function Diagnosis({ findings }: { findings: Finding[] }) {
  return (
    <ol className="space-y-4">
      {findings.map((f, i) => {
        const s = SEV[f.severity];
        return (
          <li key={f.code + f.title} className={`border-l-2 ${s.rule} pl-4`}>
            <div className="flex items-start justify-between gap-3">
              <h4 className="flex items-start gap-2 font-display text-[17px] font-semibold leading-snug text-parch">
                <s.Icon className={`mt-1 size-4 shrink-0 ${s.color}`} aria-label={s.label} />
                <span>{i === 0 && f.severity !== "info" ? <span className="sr-only">Most likely cause: </span> : null}{f.title}</span>
              </h4>
              {f.simulated && <SimTag compact />}
            </div>
            <p className="mt-1.5 max-w-[68ch] text-[13.5px] leading-relaxed text-sage">{f.explanation}</p>
            {f.recommendations.length > 0 && (
              <ol className="mt-2.5 max-w-[68ch] space-y-1.5 text-[13.5px] leading-relaxed text-parch">
                {f.recommendations.map((r, n) => (
                  <li key={r} className="grid grid-cols-[1.25rem_1fr]">
                    <span className="font-mono text-xs leading-6 text-brass">{n + 1}.</span>
                    <span dangerouslySetInnerHTML={{ __html: codeify(r) }} />
                  </li>
                ))}
              </ol>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function ClientDetail({ client, run, loading, error, onRetry }: {
  client: Client; run: Run | null; loading: boolean; error: string | null; onRetry: () => void;
}) {
  const sim = client.mode === "simulated";
  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-fern/70 px-5 pb-4 pt-4">
        <div>
          <p className="text-[13px] text-sage">Diagnosis for</p>
          <h3 className="font-display text-[28px] font-semibold leading-none text-parch">{client.name}</h3>
          <p className="mt-2 font-mono text-xs text-dim">
            {client.vpn_type} · {client.interface} · {endpoint(client.endpoint_host, client.endpoint_port)}
          </p>
        </div>
        <div className="text-right">
          {run ? (
            <>
              <p className={`font-display text-2xl font-semibold leading-none ${HEALTH_TEXT[run.overall]}`}>{HEALTH_WORD[run.overall]}</p>
              <p className="mt-1.5 text-xs text-sage">checked {ago(run.started_at)} · {run.trigger} · {run.duration_ms.toFixed(0)} ms</p>
            </>
          ) : <p className="text-sm text-sage">No checks yet</p>}
        </div>
      </div>

      {sim && (
        <p className="hatch border-b border-fern/70 px-5 py-2.5 text-[13px] text-parch">
          Simulated client (scenario “{client.sim_scenario?.replace("_", " ")}”). Tunnel, endpoint, DNS and latency readings are synthetic.
          Config validation and drop history are real.
        </p>
      )}

      {error && !run ? (
        <div className="p-5"><ErrorNote message={error} onRetry={onRetry} /></div>
      ) : loading && !run ? (
        <Loading label="Loading health checks…" />
      ) : !run ? (
        <Empty title="No health checks yet">Run a check from the tunnel table to see results.</Empty>
      ) : (
        <div className="grid gap-6 p-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <div>
            <h4 className="mb-3 font-display text-lg font-semibold text-parch">Health checks</h4>
            <ul className="grid gap-2.5 sm:grid-cols-2">
              {run.results.map((r) => <CheckCell key={r.key} r={r} />)}
            </ul>
          </div>
          <div>
            <h4 className="mb-3 font-display text-lg font-semibold text-parch">Findings and fixes</h4>
            <Diagnosis findings={run.findings} />
          </div>
        </div>
      )}
    </div>
  );
}
