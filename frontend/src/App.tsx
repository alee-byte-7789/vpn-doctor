import {
  ArrowPathIcon, ClockIcon, CpuChipIcon, GlobeAltIcon, MagnifyingGlassIcon, PlusIcon, ShieldCheckIcon, TableCellsIcon,
} from "@heroicons/react/24/solid";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { ClientDetail } from "./components/ClientDetail";
import { ClientForm } from "./components/ClientForm";
import { History } from "./components/History";
import { Interfaces } from "./components/Interfaces";
import { Overview } from "./components/Overview";
import { Topology, TopologyLegend } from "./components/Topology";
import { TunnelTable } from "./components/TunnelTable";
import { Button, Empty, ErrorNote, Loading, Panel } from "./components/ui";
import { ago } from "./format";
import type { Client, ClientInput, HostIface, Rate, Run, SystemInfo } from "./types";
import { usePolling } from "./usePolling";
import { useStream } from "./useStream";

// The SSE stream pushes changes as they happen; polling is only a safety net.
const POLL_MS = 15000;

const NAV = [
  { href: "#overview", label: "Overview", Icon: GlobeAltIcon },
  { href: "#tunnels", label: "Tunnels", Icon: TableCellsIcon },
  { href: "#diagnosis", label: "Diagnosis", Icon: ShieldCheckIcon },
  { href: "#adapters", label: "Adapters", Icon: CpuChipIcon },
  { href: "#history", label: "History", Icon: ClockIcon },
];

function Mark({ className = "size-10" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect x="0.5" y="0.5" width="31" height="31" rx="5" fill="var(--color-moss)" stroke="var(--color-brass)" />
      <path d="M5 17h5l3-8 5 15 3-7h6" fill="none" stroke="var(--color-parch)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Rail({ sys }: { sys: SystemInfo | null }) {
  return (
    <nav aria-label="Sections"
         className="sticky top-0 z-30 flex items-center gap-1 overflow-x-auto border-b border-fern/70 bg-void/95 px-3 py-2 backdrop-blur
                    lg:fixed lg:inset-y-0 lg:left-0 lg:w-[76px] lg:flex-col lg:overflow-visible lg:border-b-0 lg:border-r lg:px-0 lg:py-5">
      <a href="#overview" className="mr-2 shrink-0 lg:mb-6 lg:mr-0" aria-label="VPNDOCTOR home"><Mark /></a>
      {NAV.map(({ href, label, Icon }) => (
        <a key={href} href={href}
           className="flex shrink-0 flex-col items-center gap-1 rounded-[4px] px-2.5 py-1.5 text-sage transition-colors hover:bg-fern/30 hover:text-parch lg:w-[62px] lg:py-2.5">
          <Icon className="size-5" aria-hidden />
          <span className="text-[11px]">{label}</span>
        </a>
      ))}
      {sys && (
        <ul className="ml-auto hidden gap-3 text-[11px] text-sage sm:flex lg:ml-0 lg:mt-auto lg:flex-col lg:items-center lg:gap-2.5"
            aria-label="VPN tools on the backend host">
          {(["wg", "openvpn", "ping"] as const).map((t) => (
            <li key={t} className="flex items-center gap-1.5" title={sys.tools[t] ? `${t} found on backend host` : `${t} not installed on backend host`}>
              <span className={`size-1.5 rounded-full ${sys.tools[t] ? "bg-sage" : "bg-dim"}`} aria-hidden />
              <span className="font-mono">{t === "openvpn" ? "ovpn" : t}</span>
              <span className="sr-only">{sys.tools[t] ? "installed" : "missing"}</span>
            </li>
          ))}
        </ul>
      )}
    </nav>
  );
}

function LiveBadge({ connected, lastTick }: { connected: boolean; lastTick: number | null }) {
  const [, force] = useState(0);
  useEffect(() => {
    const t = setInterval(() => force((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const fresh = connected && lastTick != null && Date.now() - lastTick < 10000;
  return (
    <span className="inline-flex items-center gap-2 rounded-[4px] border border-fern px-2.5 py-1 text-xs" role="status">
      <span className={`size-2 rounded-full ${fresh ? "blip bg-sage" : connected ? "bg-brass" : "bg-rust"}`} aria-hidden />
      <span className="text-parch">{fresh ? "Live" : connected ? "Connected, waiting for data" : "Reconnecting…"}</span>
      {lastTick && <span className="text-dim">updated {ago(new Date(lastTick).toISOString())}</span>}
    </span>
  );
}

function NoTunnelsHelp({ onAdd, onScan, scanning }: { onAdd: () => void; onScan: () => void; scanning: boolean }) {
  return (
    <div className="grid gap-6 px-5 py-6 md:grid-cols-[1fr_auto] md:items-center">
      <div>
        <p className="font-display text-xl font-semibold text-parch">No VPN tunnel on this machine yet</p>
        <p className="mt-1 max-w-[62ch] text-sm text-sage">
          VPNDOCTOR watches your network adapters and starts monitoring a VPN the moment its adapter appears.
          Live traffic for your other adapters is already streaming below.
        </p>
        <ol className="mt-3 max-w-[62ch] space-y-1 text-sm text-parch">
          <li><span className="mr-2 font-mono text-brass">1.</span>Install WireGuard for Windows, Cloudflare WARP, ProtonVPN or any VPN client.</li>
          <li><span className="mr-2 font-mono text-brass">2.</span>Connect it.</li>
          <li><span className="mr-2 font-mono text-brass">3.</span>It shows up here within one check cycle, or press Scan now.</li>
        </ol>
      </div>
      <div className="flex gap-2 md:flex-col">
        <Button variant="primary" onClick={onScan} busy={scanning}>{!scanning && <MagnifyingGlassIcon className="size-4" aria-hidden />} Scan now</Button>
        <Button onClick={onAdd}><PlusIcon className="size-4" aria-hidden /> Add manually</Button>
      </div>
    </div>
  );
}

export default function App() {
  const [sys, setSys] = useState<SystemInfo | null>(null);
  const summary = usePolling(api.summary, POLL_MS);
  const clients = usePolling(api.clients, POLL_MS);
  const ifaces = usePolling(api.interfaces, POLL_MS);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [historyScope, setHistoryScope] = useState<"all" | "selected">("all");
  const [showAllAdapters, setShowAllAdapters] = useState(false);
  const events = usePolling(() => api.events(historyScope === "selected" ? selectedId ?? undefined : undefined),
    POLL_MS, [historyScope, selectedId]);
  const run = usePolling<Run | null>(
    () => (selectedId ? api.latestRun(selectedId).catch((e) => (e.status === 404 ? null : Promise.reject(e))) : Promise.resolve(null)),
    POLL_MS, [selectedId]);

  const [busy, setBusy] = useState<Record<string, string | undefined>>({});
  const [sweeping, setSweeping] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [editing, setEditing] = useState<Client | Partial<ClientInput> | "new" | null>(null);

  const refreshAll = useCallback(() => {
    summary.refresh(); clients.refresh(); events.refresh(); run.refresh(); ifaces.refresh();
  }, [summary, clients, events, run, ifaces]);

  const stream = useStream(refreshAll);

  useEffect(() => {
    api.system().then(setSys).catch(() => undefined);
  }, [summary.data == null]); // retry once the backend comes up

  // Seed live graphs with the history the backend already has.
  useEffect(() => {
    if (!ifaces.data) return;
    const seed: Record<string, Rate> = {};
    for (const i of ifaces.data) {
      if (i.rx_hist?.length) seed[i.name] = { rx_bps: i.rx_bps ?? 0, tx_bps: i.tx_bps ?? 0, rx_hist: i.rx_hist, tx_hist: i.tx_hist ?? [] };
    }
    stream.seed(seed);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ifaces.data]);

  // Default selection: first client with issues, otherwise the first client.
  useEffect(() => {
    const list = clients.data;
    if (!list?.length) return setSelectedId(null);
    if (!selectedId || !list.some((c) => c.id === selectedId)) {
      setSelectedId((list.find((c) => c.issue_count > 0) ?? list[0]).id);
    }
  }, [clients.data, selectedId]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  async function act(c: Client, kind: string, fn: () => Promise<unknown>, done: string) {
    setBusy((b) => ({ ...b, [c.id]: kind }));
    try {
      await fn();
      setToast({ kind: "ok", text: done });
    } catch (e) {
      setToast({ kind: "err", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy((b) => ({ ...b, [c.id]: undefined }));
      refreshAll();
    }
  }

  async function sweep() {
    setSweeping(true);
    try {
      const r = await api.checkAll();
      setToast({ kind: "ok", text: `Health checks finished for ${r.checked} tunnel${r.checked === 1 ? "" : "s"}` });
    } catch (e) {
      setToast({ kind: "err", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setSweeping(false);
      refreshAll();
    }
  }

  async function scan() {
    setScanning(true);
    try {
      const r = await api.discover();
      setToast({ kind: "ok", text: r.added ? `Found ${r.added} new VPN adapter${r.added === 1 ? "" : "s"}` : "No new VPN adapters found" });
    } catch (e) {
      setToast({ kind: "err", text: e instanceof Error ? e.message : String(e) });
    } finally {
      setScanning(false);
      refreshAll();
    }
  }

  async function save(data: ClientInput) {
    const saved = editing && editing !== "new" && "id" in editing
      ? await api.updateClient(editing.id, data) : await api.createClient(data);
    setEditing(null);
    setSelectedId(saved.id);
    setToast({ kind: "ok", text: `Monitoring ${saved.name}` });
    refreshAll();
  }

  function monitorAdapter(i: HostIface) {
    setEditing({ interface: i.name, vpn_type: i.vpn_type ?? "other", name: `${i.vpn_brand ?? "VPN"} — ${i.name}` });
  }

  const selected = clients.data?.find((c) => c.id === selectedId) ?? null;
  const backendDown = summary.error && !summary.data;
  const monitored = useMemo(() => new Set((clients.data ?? []).map((c) => c.interface)), [clients.data]);
  const hasSim = (summary.data?.simulated ?? 0) > 0;
  const vpnAdapters = (ifaces.data ?? []).filter((i) => i.kind === "vpn").length;

  return (
    <div className="lg:pl-[76px]">
      <Rail sys={sys} />

      <div className="mx-auto max-w-[1380px] px-4 pb-20 sm:px-8">
        <header id="overview" className="flex scroll-mt-6 flex-wrap items-end gap-x-8 gap-y-4 pb-6 pt-8">
          <div className="mr-auto">
            <h1 className="font-display text-[44px] font-bold leading-[0.95] text-parch sm:text-[56px]">VPNDOCTOR</h1>
            <p className="mt-2 max-w-[62ch] text-[15px] text-sage">
              Live VPN connectivity and configuration health
              {sys ? <>, measured on <span className="text-parch">{sys.platform}</span></> : null}.
            </p>
            {!backendDown && <div className="mt-3"><LiveBadge connected={stream.connected} lastTick={stream.lastTick} /></div>}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={scan} busy={scanning} disabled={!!backendDown}>
              {!scanning && <MagnifyingGlassIcon className="size-4" aria-hidden />} Scan for VPNs
            </Button>
            <Button onClick={() => setEditing("new")} disabled={!!backendDown}><PlusIcon className="size-4" aria-hidden /> Add tunnel</Button>
            <Button variant="primary" onClick={sweep} busy={sweeping} disabled={!clients.data?.length}>
              {!sweeping && <ArrowPathIcon className="size-4" aria-hidden />} Run health checks
            </Button>
          </div>
        </header>

        {backendDown ? (
          <ErrorNote message={summary.error!} onRetry={refreshAll} />
        ) : (
          <main className="space-y-6">
            {summary.error && <ErrorNote message={`Live updates paused. ${summary.error}`} onRetry={refreshAll} />}

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
              <Panel
                title="Topology"
                meta={clients.data?.length ? `${clients.data.length} tunnel${clients.data.length === 1 ? "" : "s"} monitored from this host` : "Waiting for a VPN adapter"}
                action={<TopologyLegend showSim={hasSim} />}
              >
                {clients.data?.length ? (
                  <div className="overflow-x-auto px-3 pb-3 pt-1"><div className="min-w-[620px]"><Topology clients={clients.data} selectedId={selectedId} onSelect={setSelectedId} /></div></div>
                ) : clients.loading ? <Loading /> : (
                  <NoTunnelsHelp onAdd={() => setEditing("new")} onScan={scan} scanning={scanning} />
                )}
              </Panel>
              <Panel title="Fleet readout" meta={`Checks every ${sys?.check_interval_s ?? 15}s · traffic every ${sys?.traffic_interval_s ?? 2}s`}>
                {summary.data ? <Overview summary={summary.data} /> : <Loading />}
              </Panel>
            </div>

            <Panel id="tunnels" title="VPN tunnels" meta="Select a tunnel to diagnose it">
              {clients.loading && !clients.data ? (
                <Loading label="Loading tunnels…" />
              ) : clients.error && !clients.data ? (
                <div className="p-5"><ErrorNote message={clients.error} onRetry={clients.refresh} /></div>
              ) : !clients.data?.length ? (
                <Empty title="No tunnels monitored">Connect a VPN on this machine, or add one manually.</Empty>
              ) : (
                <TunnelTable
                  clients={clients.data}
                  selectedId={selectedId}
                  busy={busy}
                  rates={stream.rates}
                  latencyWarn={sys?.latency_warn_ms ?? 150}
                  onSelect={setSelectedId}
                  onCheck={(c) => act(c, "check", () => api.checkClient(c.id), `Health check finished for ${c.name}`)}
                  onToggle={(c) => c.desired_state === "up"
                    ? act(c, "toggle", () => api.disconnect(c.id), `Disconnected ${c.name}`)
                    : act(c, "toggle", () => api.connect(c.id), `Connection attempt finished for ${c.name}`)}
                  onEdit={(c) => setEditing(c)}
                  onDelete={(c) => {
                    if (confirm(`Stop monitoring ${c.name} and delete its history?`))
                      act(c, "delete", () => api.deleteClient(c.id), `Stopped monitoring ${c.name}`);
                  }}
                />
              )}
            </Panel>

            {selected && (
              <section id="diagnosis" className="panel scroll-mt-6">
                <ClientDetail client={selected} run={run.data} loading={run.loading} error={run.error} onRetry={run.refresh} />
              </section>
            )}

            <Panel
              id="adapters"
              title="Network adapters"
              meta={`Real throughput on this host${vpnAdapters ? ` · ${vpnAdapters} VPN adapter${vpnAdapters === 1 ? "" : "s"} detected` : " · no VPN adapter detected"}`}
              action={
                <label className="flex cursor-pointer items-center gap-2 text-xs text-sage">
                  <input type="checkbox" checked={showAllAdapters} onChange={(e) => setShowAllAdapters(e.target.checked)}
                         className="size-3.5 accent-[var(--color-parch)]" />
                  Show virtual and loopback
                </label>
              }
            >
              <Interfaces items={ifaces.data} rates={stream.rates} monitored={monitored} loading={ifaces.loading}
                          error={ifaces.error} showAll={showAllAdapters} onRetry={ifaces.refresh} onMonitor={monitorAdapter} />
            </Panel>

            <Panel
              id="history"
              title="Connection history"
              meta="Attempts, connections, failures and drops, newest first"
              action={selected && (
                <div className="flex rounded-[4px] border border-fern p-0.5 text-xs" role="group" aria-label="History scope">
                  {(["all", "selected"] as const).map((s) => (
                    <button key={s} onClick={() => setHistoryScope(s)} aria-pressed={historyScope === s}
                            className={`rounded-[3px] px-3 py-1.5 ${historyScope === s ? "bg-parch font-medium text-void" : "text-sage hover:text-parch"}`}>
                      {s === "all" ? "All tunnels" : selected.name}
                    </button>
                  ))}
                </div>
              )}
            >
              <History events={events.data} loading={events.loading} error={events.error}
                       onRetry={events.refresh} showClient={historyScope === "all"} />
            </Panel>
          </main>
        )}
      </div>

      {editing && (
        <ClientForm initial={editing === "new" ? null : editing} adapters={ifaces.data ?? []}
                    simulation={!!sys?.simulation_enabled} scenarios={sys?.scenarios ?? {}}
                    onCancel={() => setEditing(null)} onSubmit={save} />
      )}

      {toast && (
        <div role="status"
             className={`fixed bottom-5 right-5 z-50 max-w-sm whitespace-pre-line rounded-[4px] border bg-moss px-4 py-3 text-sm text-parch shadow-lg shadow-black/50 ${toast.kind === "ok" ? "border-sage/60" : "border-rust/70"}`}>
          <span className={`mr-2 inline-block size-2 rounded-full ${toast.kind === "ok" ? "bg-sage" : "bg-rust"}`} aria-hidden />
          {toast.text}
        </div>
      )}
    </div>
  );
}
