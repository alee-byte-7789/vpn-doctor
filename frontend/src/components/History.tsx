import type { ConnEvent } from "../types";
import { clock, EVENT_LABEL } from "../format";
import { Dot, Empty, ErrorNote, Loading, SimTag } from "./ui";

const TONE: Record<string, { dot: string; text: string }> = {
  connected: { dot: "bg-sage", text: "text-sage" },
  connect_attempt: { dot: "bg-parch/60", text: "text-parch" },
  connect_failed: { dot: "bg-rust", text: "text-rust" },
  unexpected_disconnect: { dot: "bg-rust", text: "text-rust" },
  disconnect_failed: { dot: "bg-rust", text: "text-rust" },
  disconnected: { dot: "bg-dim", text: "text-parch" },
};

export function History({ events, loading, error, onRetry, showClient }: {
  events: ConnEvent[] | null; loading: boolean; error: string | null; onRetry: () => void; showClient: boolean;
}) {
  if (error && !events) return <ErrorNote message={error} onRetry={onRetry} />;
  if (loading && !events) return <div className="group-box"><Loading label="Loading connection history…" /></div>;
  if (!events?.length) {
    return <div className="group-box"><Empty title="No connection events yet">Events appear when a tunnel connects, drops or a connection is attempted.</Empty></div>;
  }
  return (
    <ul className="group-box overflow-hidden">
      {events.map((e) => {
        const t = TONE[e.event_type] ?? TONE.disconnected;
        return (
          <li key={e.id} className="flex items-start gap-4 border-b hairline px-4 py-2.5 last:border-b-0">
            <time dateTime={e.timestamp} className="tabular w-[150px] shrink-0 pt-px text-[12px] text-dim">{clock(e.timestamp)}</time>
            <Dot className={`mt-1.5 ${t.dot}`} />
            <div className="min-w-0 flex-1">
              <p className="text-[13px]">
                <span className={`font-semibold ${t.text}`}>{EVENT_LABEL[e.event_type] ?? e.event_type}</span>
                {showClient && <span className="text-sage"> · {e.client_name}</span>}
                {e.simulated && <span className="ml-2 align-middle"><SimTag /></span>}
              </p>
              <p className="mt-0.5 break-words text-[11.5px] text-sage/80">{(e.error ?? e.message).replace(/`/g, "")}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
