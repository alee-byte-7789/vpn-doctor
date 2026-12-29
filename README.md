# VPNDOCTOR: VPN Connectivity and Configuration Health Monitor

VPNDOCTOR monitors the VPN tunnels on the machine it runs on, using only real measurements.

- **Auto-detection:** it finds VPN adapters by itself (WireGuard, OpenVPN/TAP, Wintun, Cloudflare WARP, Tailscale, ProtonVPN, NordVPN, Mullvad, ZeroTier, AnyConnect, FortiClient, GlobalProtect…) and starts monitoring each one.
- **Health checks** (every 15 s by default): tunnel status and uptime, endpoint reachability, DNS, latency and packet loss, config validation, stability.
- **Live throughput:** per-adapter download/upload rates, sampled every 2 s and pushed to the dashboard over Server-Sent Events. Nothing waits on polling.
- **Diagnosis:** a rule-based engine explains each problem it finds and gives fix steps.
- **History:** every connect, disconnect, failure and unexpected drop is stored in SQLite.

```
React + TS + Tailwind  ◄── SSE /api/stream (traffic every 2s, "update" on every change) ──  FastAPI
        │                                                                                   │
        └──── REST /api/* (via Vite proxy) ───────────────────────────────────────────────► │
                                          scheduler: discover adapters → run checks → diagnose → SQLite
                                          sampler:   read real byte counters → rates → SSE
                                          host data: Windows PowerShell (Get-NetAdapter…), Linux /sys, macOS ifconfig
```

## Quick start

**Requirements:** Python 3.10 or later, and Node 18 or later.

```bash
# 1) Backend  → http://127.0.0.1:8000  (API docs at /docs)
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2) Frontend → http://localhost:5173
cd frontend
npm install
npm run dev
```

On first start, the backend creates `backend/vpndoctor.db`, scans your adapters and starts monitoring any VPN it finds. The page shows **Live** once the stream is connected.

**Run the tests:**

```bash
cd backend && pytest -q
```

There are 35 tests. They cover the parsers, the config validators, the diagnostics engine and the API end to end.

## Windows: "An Application Control policy has blocked this file"

Smart App Control blocks unsigned `.exe` launchers and some compiled `.pyd` modules.

- Run tools through Python instead of their launchers: use `python -m pip`, `python -m uvicorn`, `python -m pytest`.
- If SQLAlchemy fails with `DLL load failed while importing _..._cy`, remove its optional compiled speed-ups. SQLAlchemy then falls back to its pure-Python versions:
  ```powershell
  Get-ChildItem .venv\Lib\site-packages\sqlalchemy -Recurse -Filter "*_cy*.pyd" | Remove-Item
  ```
- Start the backend without `--reload` (its file watcher is also a compiled module):
  ```powershell
  python -m uvicorn app.main:app --port 8000
  ```

## What is measured, and how

| Check | How |
|---|---|
| Tunnel availability | WireGuard: `wg show <iface> dump` (handshake age; needs Administrator/root), otherwise adapter up + has IP. OpenVPN: tun/TAP adapter + process. Other VPN apps: adapter up + has IP |
| Endpoint reachability | DNS resolve + ICMP `ping` (TCP connect fallback for OpenVPN/TCP) |
| DNS resolution | System resolver |
| Latency / packet loss | `ping` to the in-tunnel peer IP; if none is set, to `1.1.1.1` over the default route (labelled as such) |
| Configuration | Parses the `.conf` / `.ovpn` file on disk |
| Stability | Unexpected drops in the last 24 h, from the database |
| Live traffic | Adapter byte counters (Get-NetAdapterStatistics / `/sys/class/net/*/statistics` / `netstat -ib`) |

There is no simulated data. Simulation mode exists only for offline demos and is off by default (`VPNDOCTOR_ENABLE_SIMULATION=1` turns it on). When it is off, any simulated clients left from older versions are deleted at startup.

## Getting a tunnel to monitor (Windows)

Any of these creates a real VPN adapter. VPNDOCTOR picks it up automatically, or straight away if you press **Scan for VPNs**.

- **Cloudflare WARP** (free): install, turn it on. The adapter is *CloudflareWARP*.
- **ProtonVPN Free**: use the app, or download a WireGuard config from your Proton account and import it into WireGuard for Windows.
- **WireGuard for Windows**: import a `.conf` and click Activate. The adapter is named after the tunnel.

For WireGuard handshake checks, run the backend from an **Administrator** PowerShell; `wg show` requires it. Without Administrator rights it falls back to checking that the adapter is up.

Set **In-tunnel peer IP** on a tunnel (e.g. `10.2.0.1` for ProtonVPN WireGuard) to measure latency inside the tunnel.

## Monitoring a real WireGuard tunnel

1. Install the tools: `sudo apt install wireguard-tools iputils-ping` (on macOS: `brew install wireguard-tools`).
2. Run the backend with permission to read WireGuard state. `wg show` needs `CAP_NET_ADMIN`, so either:
   ```bash
   sudo .venv/bin/uvicorn app.main:app --port 8000
   ```
   or grant only the capability:
   ```bash
   sudo setcap cap_net_admin+ep "$(which wg)"
   ```
3. Click **Add client** and fill in the form:
   - Mode: *Real tunnel*
   - Interface: `wg0`
   - Config path: `/etc/wireguard/wg0.conf`
   - In-tunnel peer IP: the server's tunnel address, e.g. `10.8.0.1`
4. Optional: set `VPNDOCTOR_ALLOW_TUNNEL_CONTROL=1` (backend running as root). The Connect and Disconnect buttons then run `wg-quick up` and `wg-quick down`. This is disabled by default.

For OpenVPN, the tunnel is detected from its `tun`/`tap` interface and the `openvpn` process. Start and stop it with your service manager.

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `VPNDOCTOR_CHECK_INTERVAL` | `15` | Seconds between health-check sweeps (`0` disables them) |
| `VPNDOCTOR_TRAFFIC_INTERVAL` | `2` | Seconds between live throughput samples |
| `VPNDOCTOR_AUTO_DISCOVER` | `1` | Start monitoring detected VPN adapters automatically |
| `VPNDOCTOR_LATENCY_TARGET` | `1.1.1.1` | Latency target when no in-tunnel peer IP is set |
| `VPNDOCTOR_ENABLE_SIMULATION` | `0` | Offline demo mode (off) |
| `VPNDOCTOR_DATABASE_URL` | `sqlite:///backend/vpndoctor.db` | SQLAlchemy URL |
| `VPNDOCTOR_ALLOW_TUNNEL_CONTROL` | `0` | Allow `wg-quick up/down` from the API |
| `VPNDOCTOR_LATENCY_WARN_MS` | `150` | Latency warning threshold |
| `VPNDOCTOR_LOSS_WARN_PCT` | `5` | Packet-loss warning threshold |
| `VPNDOCTOR_WG_HANDSHAKE_TIMEOUT` | `180` | A handshake older than this counts as stale |
| `VPNDOCTOR_LOG_DIR` / `VPNDOCTOR_LOG_LEVEL` | `backend/logs` / `INFO` | Structured JSON logs |
| `VPNDOCTOR_CORS_ORIGINS` | `http://localhost:5173,...` | Only needed if the UI is not served through the Vite proxy |

To reset the demo, stop the backend and delete `backend/vpndoctor.db*`.

## Project structure

```
backend/
  app/
    main.py               FastAPI app, lifespan (DB init, discovery, scheduler, traffic sampler), request logging
    config.py             Settings from env vars
    database.py models.py SQLAlchemy + SQLite: clients, health_check_runs, connection_events
    schemas.py            Pydantic models + input validation (hosts/interfaces are sanitised
                          because they are passed to ping/wg as arguments)
    api/routes.py         REST endpoints
    services/monitor.py   Runs checks, records state transitions & history, scheduler, connect/disconnect
    monitoring/
      probes.py           Real ping / TCP / DNS / interface probes (Linux, macOS, Windows ping parsing)
      wireguard.py        `wg show dump` parser, `wg-quick` wrapper
      openvpn.py          tun/tap + process detection
      config_validator.py WireGuard .conf and OpenVPN .ovpn validation
      hostnet.py          Real network adapters + VPN detection (Windows/Linux/macOS)
      simulator.py        Offline demo mode only (disabled by default)
      checks.py           The health-check suite
    diagnostics/engine.py Rules → findings with explanations and recommendations
    services/discovery.py Auto-monitors detected VPN adapters
    services/traffic.py   Live throughput sampler
    services/bus.py       Pub/sub behind the SSE stream
  tests/fixtures/         Config files for validator tests
  tests/                  pytest suite
frontend/
  src/App.tsx             Dashboard layout, polling, actions
  src/components/         Overview, TunnelTable (+ latency Sparkline), ClientDetail
                          (health checks + diagnostics), History, ClientForm
  src/api.ts types.ts     Typed API client
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/api/summary` | Overview counts, average latency, drops in the last 24h |
| GET | `/api/system` | Tools detected on the host, check interval, scenarios |
| GET, POST | `/api/clients` | List or create clients (a check runs immediately after create) |
| GET, PATCH, DELETE | `/api/clients/{id}` | Read, update or delete one client |
| POST | `/api/clients/{id}/check` | Run a manual health check for one client |
| POST | `/api/checks/run` | Run a manual health check for all clients |
| GET | `/api/clients/{id}/runs/latest` | Latest check results and diagnosis |
| GET | `/api/clients/{id}/runs` | Check history |
| POST | `/api/clients/{id}/connect` | Connect the tunnel |
| POST | `/api/clients/{id}/disconnect` | Disconnect the tunnel |
| GET | `/api/events?client_id=&event_type=&limit=` | Connection history |
| GET | `/api/interfaces` | Host adapters with live rates |
| POST | `/api/discover` | Rescan for VPN adapters |
| GET | `/api/stream` | Server-Sent Events: `traffic`, `update` |

Interactive API docs are at http://127.0.0.1:8000/docs.

**Connection event types:**

- `connect_attempt`
- `connected`
- `connect_failed`
- `disconnected`
- `unexpected_disconnect`: the tunnel dropped while it was meant to be up
- `disconnect_failed`
