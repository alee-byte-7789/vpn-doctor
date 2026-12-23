import type { ConnEvent } from "../types";
import { clock, EVENT_LABEL } from "../format";
import { Empty, ErrorNote, Loading, SimTag } from "./ui";

const TONE: Record<string, { dot: string; text: string }> = {
  connected: { dot: "bg-sage", text: "text-sage" },
  connect_attempt: { dot: "bg-parch", text: "text-parch" },
  connect_failed: { dot: "bg-rust", text: "text-rust" },
  unexpected_disconnect: { dot: "bg-rust", text: "text-rust" },
  disconnect_failed: { dot: "bg-rust", text: "text-rust" },
  disconnected: { dot: "bg-dim", text: "text-parch" },
};

export function History({ events, loading, error, onRetry, showClient }: {
  events: ConnEvent[] | null; loading: boolean; error: string | null; onRetry: () => void; showClient: boolean;
}) {
  if (error && !events) return <div className="p-5"><ErrorNote message={error} onRetry={onRetry} /></div>;
  if (loading && !events) return <Loading label="Loading connection history…" />;
  if (!events?.length) {
    return <Empty title="No connection events yet">Events appear when a tunnel connects, drops or a connection attempt is made.</Empty>;
  }
  return (
    <div className="max-h-[460px] overflow-y-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Connection events, newest first</caption>
        <tbody>
          {events.map((e) => {
            const t = TONE[e.event_type] ?? TONE.disconnected;
            return (
              <tr key={e.id} className="border-b border-fern/35 align-top last:border-0">
                <td className="w-[170px] whitespace-nowrap py-2.5 pl-5 pr-3">
                  <time dateTime={e.timestamp} className="tabular font-mono text-xs text-dim">{clock(e.timestamp)}</time>
                </td>
                <td className="w-6 py-3"><span className={`block size-2 rounded-full ${t.dot}`} aria-hidden /></td>
                <td className="py-2.5 pr-5">
                  <p>
                    <span className={`font-medium ${t.text}`}>{EVENT_LABEL[e.event_type] ?? e.event_type}</span>
                    {showClient && <span className="text-sage"> · {e.client_name}</span>}
                    {e.simulated && <span className="ml-2 align-middle"><SimTag compact /></span>}
                  </p>
                  <p className="text-xs text-parch/60">{e.message}</p>
                  {e.error && <p className="mt-0.5 break-words font-mono text-[11px] text-rust/90">{e.error}</p>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
