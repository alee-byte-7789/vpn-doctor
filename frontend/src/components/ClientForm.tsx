import { XMarkIcon } from "@heroicons/react/20/solid";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import type { Client, ClientInput, HostIface } from "../types";
import { Button, ErrorNote } from "./ui";

const EMPTY: ClientInput = {
  name: "", vpn_type: "wireguard", mode: "real", interface: "", config_path: "",
  endpoint_host: "", endpoint_port: null, tunnel_peer_ip: "", dns_test_host: "example.com", sim_scenario: null,
};

const input = "w-full rounded-lg border border-fern/50 bg-void/60 px-3 py-1.5 text-[13px] text-parch placeholder:text-dim focus:border-brass/70 focus:outline-none";

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-[12px] font-medium text-sage">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-[11px] text-dim">{hint}</span>}
    </label>
  );
}

export function ClientForm({ initial, adapters, simulation, scenarios, onCancel, onSubmit }: {
  initial: Client | Partial<ClientInput> | null;
  adapters: HostIface[];
  simulation: boolean;
  scenarios: Record<string, string>;
  onCancel: () => void;
  onSubmit: (data: ClientInput) => Promise<void>;
}) {
  const editing = !!initial && "id" in initial;
  const [form, setForm] = useState<ClientInput>(() => ({ ...EMPTY, ...(initial ? pick(initial) : {}) }));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const set = <K extends keyof ClientInput>(k: K, v: ClientInput[K]) => setForm((f) => ({ ...f, [k]: v }));
  const usable = adapters.filter((a) => a.kind !== "loopback");

  function pickAdapter(name: string) {
    set("interface", name);
    const a = adapters.find((x) => x.name === name);
    if (a?.kind === "vpn" && a.vpn_type) set("vpn_type", a.vpn_type);
    if (!form.name && a) set("name", `${a.vpn_brand ?? "VPN"} — ${a.name}`);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        ...form,
        mode: simulation ? form.mode : "real",
        config_path: form.config_path || null,
        endpoint_host: form.endpoint_host || null,
        endpoint_port: form.endpoint_port || null,
        tunnel_peer_ip: form.tunnel_peer_ip || null,
        sim_scenario: simulation && form.mode === "simulated" ? form.sim_scenario || "healthy" : null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} onClose={onCancel}
            className="m-auto w-[min(560px,calc(100vw-2rem))] rounded-2xl border border-parch/10 bg-[#141c15]/95 p-0 text-parch shadow-2xl shadow-black/60 backdrop:bg-void/70 backdrop:backdrop-blur-sm">
      <form onSubmit={submit}>
        <header className="flex items-center justify-between border-b hairline px-5 py-3">
          <h2 className="text-[14px] font-semibold">{editing ? `Edit ${(initial as Client).name}` : "Monitor a VPN tunnel"}</h2>
          <button type="button" onClick={onCancel} aria-label="Close" className="text-sage hover:text-parch"><XMarkIcon className="size-5" /></button>
        </header>
        <div className="grid max-h-[70vh] gap-4 overflow-y-auto px-5 py-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label="Network adapter" hint="The tunnel's adapter on the backend host. VPN adapters are detected automatically.">
              <input className={`${input} font-mono`} required list="adapters" value={form.interface}
                     onChange={(e) => pickAdapter(e.target.value)} placeholder="wg0, ProtonVPN, Local Area Connection* 3" />
              <datalist id="adapters">
                {usable.map((a) => (
                  <option key={a.name} value={a.name}>{a.kind === "vpn" ? `${a.vpn_brand} · ` : ""}{a.description || a.kind}{a.up ? "" : " (down)"}</option>
                ))}
              </datalist>
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Name"><input className={input} required value={form.name} onChange={(e) => set("name", e.target.value)} placeholder="Office tunnel" /></Field>
          </div>
          <Field label="VPN type">
            <select className={input} value={form.vpn_type} onChange={(e) => set("vpn_type", e.target.value as ClientInput["vpn_type"])}>
              <option value="wireguard">WireGuard</option>
              <option value="openvpn">OpenVPN</option>
              <option value="other">Other VPN app (WARP, Proton, Tailscale…)</option>
            </select>
          </Field>
          <Field label="In-tunnel peer IP" hint="Pinged for tunnel latency, e.g. 10.2.0.1">
            <input className={`${input} font-mono`} value={form.tunnel_peer_ip ?? ""} onChange={(e) => set("tunnel_peer_ip", e.target.value)} placeholder="optional" />
          </Field>
          {simulation && (
            <Field label="Monitoring mode">
              <select className={input} value={form.mode} onChange={(e) => set("mode", e.target.value as ClientInput["mode"])}>
                <option value="real">Real tunnel</option>
                <option value="simulated">Simulated</option>
              </select>
            </Field>
          )}
          {simulation && form.mode === "simulated" && (
            <Field label="Scenario">
              <select className={input} value={form.sim_scenario ?? "healthy"} onChange={(e) => set("sim_scenario", e.target.value)}>
                {Object.entries(scenarios).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
          )}
          <Field label="Server endpoint" hint="Leave blank to read it from the config">
            <input className={`${input} font-mono`} value={form.endpoint_host ?? ""} onChange={(e) => set("endpoint_host", e.target.value)} placeholder="vpn.example.com" />
          </Field>
          <Field label="Port">
            <input className={`${input} font-mono`} type="number" min={1} max={65535} value={form.endpoint_port ?? ""}
                   onChange={(e) => set("endpoint_port", e.target.value ? Number(e.target.value) : null)} placeholder="51820" />
          </Field>
          {form.vpn_type !== "other" && (
            <div className="sm:col-span-2">
              <Field label="Config file path" hint="Path on the backend host; validated on every check">
                <input className={`${input} font-mono`} value={form.config_path ?? ""} onChange={(e) => set("config_path", e.target.value)}
                       placeholder={form.vpn_type === "wireguard" ? "optional, e.g. C:\\vpn\\wg0.conf" : "optional, e.g. C:\\Users\\you\\OpenVPN\\config\\office.ovpn"} />
              </Field>
            </div>
          )}
          <div className="sm:col-span-2">
            <Field label="DNS test hostname">
              <input className={`${input} font-mono`} value={form.dns_test_host} onChange={(e) => set("dns_test_host", e.target.value)} />
            </Field>
          </div>
          {error && <div className="sm:col-span-2"><ErrorNote message={error} /></div>}
        </div>
        <footer className="flex justify-end gap-2 border-t hairline px-5 py-3">
          <Button type="button" onClick={onCancel}>Cancel</Button>
          <Button type="submit" variant="primary" busy={saving}>{editing ? "Save and re-check" : "Start monitoring"}</Button>
        </footer>
      </form>
    </dialog>
  );
}

function pick(c: Client | Partial<ClientInput>): Partial<ClientInput> {
  const { name, vpn_type, mode, interface: iface, config_path, endpoint_host, endpoint_port, tunnel_peer_ip, dns_test_host, sim_scenario } = c as ClientInput;
  return Object.fromEntries(Object.entries({ name, vpn_type, mode, interface: iface, config_path, endpoint_host, endpoint_port, tunnel_peer_ip, dns_test_host, sim_scenario })
    .filter(([, v]) => v !== undefined)) as Partial<ClientInput>;
}
