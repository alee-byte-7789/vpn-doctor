import { ArrowPathIcon, ClockIcon, CpuChipIcon, MagnifyingGlassIcon, PlusIcon, Squares2X2Icon, ShieldCheckIcon } from "@heroicons/react/20/solid";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { ClientDetail } from "./components/ClientDetail";
import { ClientForm } from "./components/ClientForm";
import { History } from "./components/History";
import { Interfaces } from "./components/Interfaces";
import { Overview } from "./components/Overview";
import { Topology, TopologyLegend } from "./components/Topology";
import { TunnelTable } from "./components/TunnelTable";
import { Button, Empty, ErrorNote, Group, Loading } from "./components/ui";
import { ago } from "./format";
import type { Client, ClientInput, HostIface, Rate, Run, SystemInfo } from "./types";
import { usePolling } from "./usePolling";
import { useStream } from "./useStream";

const POLL_MS = 15000;
type View = "overview" | "tunnels" | "adapters" | "history";

function Mark() {
  return (
    <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
      <rect width="32" height="32" rx="8" fill="var(--color-moss)" />
      <rect x="0.5" y="0.5" width="31" height="31" rx="7.5" fill="none" stroke="rgb(217 199 163 / 0.18)" />
      <path d="M6 17h5l3-7 5 13 3-6h4" fill="none" stroke="var(--color-brass)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function LiveBadge({ connected, lastTick }: { connected: boolean; lastTick: number | null }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const fresh = connected && lastTick != null && Date.now() - lastTick < 10000;
  return (
    <span className="glass inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-[11.5px]" role="status">
      <span className={`size-1.5 rounded-full ${fresh ? "breathe bg-sage" : connected ? "bg-brass" : "bg-rust"}`} aria-hidden />
      <span className="text-parch">{fresh ? "Live" : connected ? "Waiting for data" : "Reconnecting"}</span>
    </span>
  );
}

function NavItem({ active, onClick, icon, label, count }: {
  active: boolean; onClick: () => void; icon: ReactNode; label: string; count?: number;
}) {
  return (
    <button onClick={onClick} aria-current={active ? "page" : undefined}
            className={`flex h-8 w-full items-center gap-2.5 rounded-lg px-2.5 text-[13px] transition-colors ${active ? "glass text-parch" : "text-sage hover:bg-parch/[0.05] hover:text-parch"}`}>
      <span className={active ? "text-brass" : ""}>{icon}</span>
      <span className="flex-1 text-left">{label}</span>
      {count != null && count > 0 && <span className="tabular text-[11.5px] text-dim">{count}</span>}
    </button>
  );
}

function NoTunnels({ onAdd, onScan, scanning }: { onAdd: () => void; onScan: () => void; scanning: boolean }) {
  return (
    <div className="group-box px-6 py-14 text-center">
      <p className="text-[15px] font-semibold text-parch">No VPN tunnel on this computer</p>
      <p className="mx-auto mt-1.5 max-w-md text-[12.5px] leading-relaxed text-sage">
        Connect WireGuard, OpenVPN, Cloudflare WARP or any VPN client. Its adapter is picked up automatically within one check.
      </p>
      <div className="mt-5 flex justify-center gap-2">
        <Button variant="primary" onClick={onScan} busy={scanning}>{!scanning && <MagnifyingGlassIcon className="size-3.5" aria-hidden />}Scan now</Button>
        <Button onClick={onAdd}><PlusIcon className="size-3.5" aria-hidden />Add manually</Button>
      </div>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<View>("overview");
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
  }, [summary.data == null]);

  useEffect(() => {
    if (!ifaces.data) return;
    const seed: Record<string, Rate> = {};
    for (const i of ifaces.data) {
      if (i.rx_hist?.length) seed[i.name] = { rx_bps: i.rx_bps ?? 0, tx_bps: i.tx_bps ?? 0, rx_hist: i.rx_hist, tx_hist: i.tx_hist ?? [] };
    }
    stream.seed(seed);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ifaces.data]);

  useEffect(() => {
    const list = clients.data;
    if (!list?.length) return setSelectedId(null);
    if (!selectedId || !list.some((c) => c.id === selectedId)) {
      setSelectedId((list.find((c) => c.issue_count > 0) ?? list[0]).id);
    }
  }, [clients.data, selectedId]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4500);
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
      setToast({ kind: "ok", text: `Checked ${r.checked} tunnel${r.checked === 1 ? "" : "s"}` });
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
      setToast({ kind: "ok", text: r.added ? `Found ${r.added} new VPN adapter${r.added === 1 ? "" : "s"}` : "No new VPN adapters" });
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
    setView("tunnels");
    setToast({ kind: "ok", text: `Monitoring ${saved.name}` });
    refreshAll();
  }

  function monitorAdapter(i: HostIface) {
    setEditing({ interface: i.name, vpn_type: i.vpn_type ?? "other", name: `${i.vpn_brand ?? "VPN"} — ${i.name}` });
  }

  function openTunnel(id: string) {
    setSelectedId(id);
    setView("tunnels");
  }

  const selected = clients.data?.find((c) => c.id === selectedId) ?? null;
  const backendDown = summary.error && !summary.data;
  const monitored = useMemo(() => new Set((clients.data ?? []).map((c) => c.interface)), [clients.data]);
  const vpnAdapters = (ifaces.data ?? []).filter((i) => i.kind === "vpn").length;
  const hasTunnels = !!clients.data?.length;

  const TITLES: Record<View, [string, string]> = {
    overview: ["Overview", sys ? `Measured on ${sys.platform} · checks every ${sys.check_interval_s} s` : "Live VPN health"],
    tunnels: ["Tunnels", `${clients.data?.length ?? 0} monitored`],
    adapters: ["Adapters", `Real throughput on this computer · ${vpnAdapters} VPN adapter${vpnAdapters === 1 ? "" : "s"}`],
    history: ["History", "Connections, failures and drops"],
  };

  return (
    <div className="flex min-h-screen">
      <aside className="sidebar fixed inset-y-0 left-0 z-30 hidden w-[224px] flex-col border-r border-parch/[0.07] px-3 pb-4 pt-5 md:flex">
        <div className="flex items-center gap-2.5 px-2">
          <Mark />
          <div>
            <p className="text-[13.5px] font-semibold leading-tight tracking-wide text-parch">VPNDOCTOR</p>
            <p className="text-[11px] text-dim">VPN health monitor</p>
          </div>
        </div>
        <nav className="mt-7 space-y-0.5" aria-label="Views">
          <NavItem active={view === "overview"} onClick={() => setView("overview")} icon={<Squares2X2Icon className="size-4" />} label="Overview" />
          <NavItem active={view === "tunnels"} onClick={() => setView("tunnels")} icon={<ShieldCheckIcon className="size-4" />} label="Tunnels" count={clients.data?.length} />
          <NavItem active={view === "adapters"} onClick={() => setView("adapters")} icon={<CpuChipIcon className="size-4" />} label="Adapters" count={ifaces.data?.filter((i) => i.kind !== "virtual" && i.kind !== "loopback").length} />
          <NavItem active={view === "history"} onClick={() => setView("history")} icon={<ClockIcon className="size-4" />} label="History" />
        </nav>
        <div className="mt-auto space-y-3 px-2">
          {!backendDown && <LiveBadge connected={stream.connected} lastTick={stream.lastTick} />}
          {sys && (
            <ul className="space-y-1 text-[11px] text-dim" aria-label="Tools on this computer">
              {(["wg", "openvpn", "ping"] as const).map((t) => (
                <li key={t} className="flex items-center gap-2">
                  <span className={`size-1.5 rounded-full ${sys.tools[t] ? "bg-sage" : "bg-dim/60"}`} aria-hidden />
                  <span className="font-mono">{t}</span>
                  <span className="ml-auto">{sys.tools[t] ? "found" : "not installed"}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>

      <div className="min-w-0 flex-1 md:pl-[224px]">
        <header className="sticky top-0 z-20 border-b border-parch/[0.06] bg-void/55 backdrop-blur-xl">
          <div className="mx-auto flex max-w-[1180px] flex-wrap items-center gap-3 px-6 py-3.5">
            <div className="mr-auto min-w-0">
              <h1 className="font-display text-[19px] font-semibold leading-tight text-parch">{TITLES[view][0]}</h1>
              <p className="truncate text-[11.5px] text-sage">{TITLES[view][1]}</p>
            </div>
            <nav className="glass flex rounded-full p-0.5 md:hidden" aria-label="Views">
              {(["overview", "tunnels", "adapters", "history"] as View[]).map((v) => (
                <button key={v} onClick={() => setView(v)} className={`rounded-full px-2.5 py-1 text-[11.5px] capitalize ${view === v ? "bg-parch/15 text-parch" : "text-sage"}`}>{v}</button>
              ))}
            </nav>
            <Button onClick={scan} busy={scanning} disabled={!!backendDown}>
              {!scanning && <MagnifyingGlassIcon className="size-3.5" aria-hidden />}Scan
            </Button>
            <Button onClick={() => setEditing("new")} disabled={!!backendDown}><PlusIcon className="size-3.5" aria-hidden />Add</Button>
            <Button variant="primary" onClick={sweep} busy={sweeping} disabled={!hasTunnels}>
              {!sweeping && <ArrowPathIcon className="size-3.5" aria-hidden />}Run checks
            </Button>
          </div>
        </header>

        <main className="mx-auto max-w-[1180px] px-6 pb-16 pt-6">
          {backendDown ? (
            <ErrorNote message={summary.error!} onRetry={refreshAll} />
          ) : (
            <div key={view} className="view-in space-y-7">
              {summary.error && <ErrorNote message={`Live updates paused. ${summary.error}`} onRetry={refreshAll} />}

              {view === "overview" && (
                <>
                  {summary.data ? <Overview summary={summary.data} /> : <div className="group-box"><Loading /></div>}
                  <Group title="Topology" action={hasTunnels ? <TopologyLegend /> : undefined}>
                    {hasTunnels ? (
                      <div className="overflow-x-auto px-4 py-2"><div className="mx-auto min-w-[600px] max-w-[760px]">
                        <Topology clients={clients.data!} selectedId={selectedId} onSelect={openTunnel} />
                      </div></div>
                    ) : clients.loading ? <Loading /> : <NoTunnels onAdd={() => setEditing("new")} onScan={scan} scanning={scanning} />}
                  </Group>
                  <Group title="Recent activity" action={<button onClick={() => setView("history")} className="text-[11.5px] text-brass hover:text-parch">Show all</button>}>
                    {events.data?.length ? (
                      events.data.slice(0, 4).map((e) => (
                        <div key={e.id} className="flex items-center gap-3 border-b hairline px-4 py-2.5 text-[12.5px] last:border-b-0">
                          <span className={`size-1.5 rounded-full ${e.event_type.includes("fail") || e.event_type === "unexpected_disconnect" ? "bg-rust" : e.event_type === "connected" ? "bg-sage" : "bg-dim"}`} aria-hidden />
                          <span className="text-parch">{e.client_name}</span>
                          <span className="text-sage">{e.message.toLowerCase()}</span>
                          <span className="tabular ml-auto text-[11.5px] text-dim">{ago(e.timestamp)}</span>
                        </div>
                      ))
                    ) : <p className="px-4 py-4 text-[12.5px] text-sage">Nothing yet.</p>}
                  </Group>
                </>
              )}

              {view === "tunnels" && (
                clients.loading && !clients.data ? <div className="group-box"><Loading label="Loading tunnels…" /></div>
                : !hasTunnels ? <NoTunnels onAdd={() => setEditing("new")} onScan={scan} scanning={scanning} />
                : (
                  <div className="grid items-start gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
                    <TunnelTable clients={clients.data!} selectedId={selectedId} latencyWarn={sys?.latency_warn_ms ?? 150} onSelect={setSelectedId} />
                    {selected ? (
                      <ClientDetail
                        client={selected} run={run.data} rates={stream.rates} busy={busy[selected.id]}
                        loading={run.loading} error={run.error} onRetry={run.refresh}
                        onCheck={() => act(selected, "check", () => api.checkClient(selected.id), `Checked ${selected.name}`)}
                        onToggle={() => selected.desired_state === "up"
                          ? act(selected, "toggle", () => api.disconnect(selected.id), `Disconnected ${selected.name}`)
                          : act(selected, "toggle", () => api.connect(selected.id), `Connection attempt finished for ${selected.name}`)}
                        onEdit={() => setEditing(selected)}
                        onDelete={() => {
                          if (confirm(`Stop monitoring ${selected.name} and delete its history?`))
                            act(selected, "delete", () => api.deleteClient(selected.id), `Stopped monitoring ${selected.name}`);
                        }}
                      />
                    ) : <div className="group-box"><Empty title="Select a tunnel" /></div>}
                  </div>
                )
              )}

              {view === "adapters" && (
                <section>
                  <div className="mb-3 flex justify-end">
                  <label className="flex cursor-pointer items-center gap-2 text-[11.5px] text-sage">
                    <input type="checkbox" checked={showAllAdapters} onChange={(e) => setShowAllAdapters(e.target.checked)} className="size-3.5 accent-[var(--color-brass)]" />
                    Show virtual and loopback
                  </label>
                  </div>
                  <Interfaces items={ifaces.data} rates={stream.rates} monitored={monitored} loading={ifaces.loading}
                              error={ifaces.error} showAll={showAllAdapters} onRetry={ifaces.refresh} onMonitor={monitorAdapter} />
                </section>
              )}

              {view === "history" && (
                <section>
                  {selected && (
                    <div className="mb-3 flex justify-end">
                      <div className="glass flex rounded-full p-0.5 text-[11.5px]" role="group" aria-label="History scope">
                        {(["all", "selected"] as const).map((s) => (
                          <button key={s} onClick={() => setHistoryScope(s)} aria-pressed={historyScope === s}
                                  className={`rounded-full px-3 py-1 transition-colors ${historyScope === s ? "bg-parch/15 text-parch" : "text-sage hover:text-parch"}`}>
                            {s === "all" ? "All tunnels" : selected.name}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  <History events={events.data} loading={events.loading} error={events.error}
                           onRetry={events.refresh} showClient={historyScope === "all"} />
                </section>
              )}
            </div>
          )}
        </main>
      </div>

      {editing && (
        <ClientForm initial={editing === "new" ? null : editing} adapters={ifaces.data ?? []}
                    simulation={!!sys?.simulation_enabled} scenarios={sys?.scenarios ?? {}}
                    onCancel={() => setEditing(null)} onSubmit={save} />
      )}

      {toast && (
        <div role="status"
             className="glass fixed bottom-5 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-full px-4 py-2 text-[12.5px] text-parch">
          <span className={`size-1.5 rounded-full ${toast.kind === "ok" ? "bg-sage" : "bg-rust"}`} aria-hidden />
          {toast.text}
        </div>
      )}
    </div>
  );
}
