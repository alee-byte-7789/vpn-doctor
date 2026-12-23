"""Rule-based diagnostic engine.

Takes the results of a health-check run and turns them into findings:
a plain-language explanation of what is wrong plus concrete recommendations.
Rules are ordered so the most likely root cause is reported first and
downstream symptoms (e.g. "latency unavailable" when the tunnel is down) are
not reported as separate problems.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Finding:
    code: str
    severity: str  # critical | warning | info
    title: str
    explanation: str
    recommendations: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    simulated: bool = False


# Explanations + fixes for configuration issue codes from config_validator.
CONFIG_ADVICE: dict[str, tuple[str, list[str]]] = {
    "missing_file": ("The configured VPN config file does not exist, so the tunnel cannot be brought up.",
                     ["Check the config path for this client.", "WireGuard configs usually live in /etc/wireguard/<iface>.conf."]),
    "unreadable": ("The config file exists but the monitor cannot read it.",
                   ["Check file ownership and permissions.", "Run the backend as a user that can read the file."]),
    "invalid_private_key": ("The PrivateKey is not a valid WireGuard key, so the interface will refuse to start.",
                            ["Generate a key pair: `wg genkey | tee privatekey | wg pubkey > publickey`.",
                             "Make sure the key was not truncated when copy-pasted (44 characters ending in '=')."]),
    "missing_private_key": ("WireGuard needs a PrivateKey in [Interface] to authenticate.",
                            ["Add `PrivateKey = <key>` under [Interface]."]),
    "invalid_public_key": ("The server PublicKey is malformed, so handshakes can never succeed.",
                           ["Copy the server's public key again from the server (`wg show <iface> public-key`)."]),
    "missing_public_key": ("The peer has no PublicKey, so the client cannot identify the server.",
                           ["Add `PublicKey = <server public key>` under [Peer]."]),
    "missing_address": ("Without an Address the tunnel interface has no IP, so no traffic can flow.",
                        ["Add `Address = 10.x.x.x/32` (the IP assigned to this client by the server)."]),
    "invalid_address": ("The interface Address is not a valid IP/CIDR.", ["Use the format `10.8.0.2/32`."]),
    "no_peers": ("No [Peer] section means there is no server to connect to.", ["Add a [Peer] block for the VPN server."]),
    "missing_allowed_ips": ("No AllowedIPs means no traffic is routed into the tunnel and replies are dropped.",
                            ["Set `AllowedIPs = 0.0.0.0/0` for full tunnel, or the server subnet (e.g. 10.8.0.0/24) for split tunnel."]),
    "invalid_allowed_ips": ("AllowedIPs contains values that are not valid CIDR ranges.", ["Use comma-separated CIDRs like `10.8.0.0/24, 192.168.50.0/24`."]),
    "invalid_endpoint": ("The Endpoint is not a valid host:port pair.", ["Use `Endpoint = vpn.example.com:51820`."]),
    "missing_endpoint": ("Without an Endpoint this client cannot initiate the tunnel.", ["Add `Endpoint = <server>:<port>` under [Peer]."]),
    "invalid_keepalive": ("PersistentKeepalive must be a number of seconds.", ["Use `PersistentKeepalive = 25`."]),
    "no_keepalive": ("Behind NAT, idle UDP mappings expire and the server can no longer reach the client.",
                     ["Add `PersistentKeepalive = 25` under [Peer]."]),
    "insecure_permissions": ("The config contains a private key and is readable by other local users.",
                             ["Run `chmod 600 <config>`."]),
    "no_remote": ("OpenVPN has no `remote` server to connect to.", ["Add `remote <server> 1194 udp`."]),
    "invalid_remote": ("The `remote` directive has an invalid host or port.", ["Use `remote vpn.example.com 1194`."]),
    "no_dev": ("OpenVPN needs `dev tun` (routed) or `dev tap` (bridged).", ["Add `dev tun`."]),
    "invalid_proto": ("The protocol must be udp or tcp.", ["Use `proto udp` unless UDP is blocked on the network."]),
    "missing_ca": ("Without the CA certificate the client cannot verify the server and TLS fails.",
                   ["Add `ca ca.crt` or an inline <ca> block from your server's PKI."]),
    "missing_cert": ("Certificate authentication requires a client certificate.", ["Add `cert client.crt` or an inline <cert> block, or use auth-user-pass."]),
    "missing_key": ("Certificate authentication requires the client private key.", ["Add `key client.key` or an inline <key> block."]),
    "ca_not_found": ("The referenced CA file does not exist next to the config.", ["Copy the CA file or fix the relative path."]),
    "cert_not_found": ("The referenced client certificate file does not exist.", ["Copy the certificate or fix the path."]),
    "key_not_found": ("The referenced client key file does not exist.", ["Copy the key or fix the path."]),
    "auth_file_not_found": ("The auth-user-pass credentials file is missing; OpenVPN will prompt or fail.", ["Create the file (username on line 1, password on line 2) with chmod 600."]),
    "weak_cipher": ("The configured cipher is deprecated and removed in OpenVPN 2.6.", ["Replace with `data-ciphers AES-256-GCM:CHACHA20-POLY1305`."]),
    "compression": ("Compression over an encrypted channel enables VORACLE attacks and is deprecated.", ["Remove `comp-lzo`/`compress`."]),
    "no_server_verification": ("Without `remote-cert-tls server` a client certificate could impersonate the server.", ["Add `remote-cert-tls server`."]),
    "unclosed_block": ("An inline certificate/key block is not closed, so the rest of the file is ignored.", ["Add the matching closing tag."]),
    "not_client": ("The file doesn't declare client mode.", ["Add `client` at the top of the file."]),
}


def _by_key(results: list[dict]) -> dict[str, dict]:
    return {r["key"]: r for r in results}


def diagnose(results: list[dict], vpn_type: str, desired_up: bool = True) -> list[Finding]:
    r = _by_key(results)
    sim = any(x["source"] == "simulated" for x in results)
    findings: list[Finding] = []

    def add(code, sev, title, expl, recs, checks, simulated=sim):
        findings.append(Finding(code, sev, title, expl, recs, checks, simulated))

    tunnel, endpoint, dns = r.get("tunnel", {}), r.get("endpoint", {}), r.get("dns", {})
    latency, loss, cfg, stab = r.get("latency", {}), r.get("packet_loss", {}), r.get("config", {}), r.get("stability", {})
    t_details = tunnel.get("details", {})
    tunnel_down = tunnel.get("status") == "fail"
    tunnel_up = tunnel.get("status") in {"pass", "warn"}

    # 1. Tooling problems on the monitoring host
    if t_details.get("wg_missing"):
        add("wireguard_missing", "critical", "WireGuard is not installed on this host",
            "The `wg` tool was not found, so VPNDOCTOR cannot query or bring up WireGuard tunnels here.",
            ["Install WireGuard: `sudo apt install wireguard-tools` (Debian/Ubuntu) or `brew install wireguard-tools` (macOS).",
             "Or switch this client to simulation mode for demonstration."], ["tunnel"], False)
    elif t_details.get("ovpn_missing"):
        add("openvpn_missing", "critical", "OpenVPN is not installed on this host",
            "The `openvpn` binary was not found, so no OpenVPN tunnel can exist on this machine.",
            ["Install OpenVPN: `sudo apt install openvpn`.", "Or switch this client to simulation mode for demonstration."],
            ["tunnel"], False)
    elif "Permission denied" in str(t_details.get("wg_error", "")):
        add("wg_permission", "warning", "Insufficient privileges to inspect WireGuard",
            "`wg show` needs CAP_NET_ADMIN. Without it, handshake freshness cannot be verified.",
            ["Run the backend with sudo, or grant the capability: `sudo setcap cap_net_admin+ep $(which wg)`."], ["tunnel"], False)

    # 2. Configuration errors — usually the root cause when present
    cfg_issues = cfg.get("details", {}).get("issues", [])
    cfg_errors = [i for i in cfg_issues if i["severity"] == "error"]
    for issue in cfg_issues:
        expl, recs = CONFIG_ADVICE.get(issue["code"], ("", []))
        loc = f" (line {issue['line']})" if issue.get("line") else ""
        add(f"config_{issue['code']}", "critical" if issue["severity"] == "error" else "warning",
            issue["message"] + loc, expl or issue["message"], recs, ["config"], False)

    # 3. Tunnel down — work out why
    if tunnel_down and desired_up:
        ep_details = endpoint.get("details", {})
        if ep_details.get("resolve_failed"):
            add("endpoint_dns", "critical", "VPN server hostname does not resolve",
                f"The server hostname could not be resolved ({ep_details.get('dns_error')}). The client cannot find the server.",
                ["Check the hostname spelling in the config / client settings.",
                 "Verify general DNS works on this machine (`nslookup <host>`).",
                 "If using dynamic DNS, confirm the record is updated."], ["endpoint", "tunnel"])
        elif endpoint.get("status") == "fail":
            add("endpoint_unreachable", "critical", "VPN server is unreachable",
                "The tunnel is down and the server does not respond to probes. The server may be offline, or a firewall is blocking the path.",
                ["Confirm the VPN server/service is running.",
                 f"Check that the server firewall allows the VPN port ({'UDP 51820 by default' if vpn_type == 'wireguard' else 'UDP/TCP 1194 by default'}).",
                 "Test from another network — some ISPs/corporate networks block VPN traffic.",
                 "Verify the endpoint IP/port matches the server."], ["endpoint", "tunnel"])
        elif cfg_errors or t_details.get("wg_missing") or t_details.get("ovpn_missing"):
            pass  # root cause already reported above
        elif "handshake" in tunnel.get("message", "") or "stale" in tunnel.get("message", ""):
            add("handshake_failure", "critical", "Server reachable but WireGuard handshake is failing",
                "Packets reach the server host but no handshake completes. This almost always means a key or port mismatch.",
                ["Check the server has this client's public key in a [Peer] block with matching AllowedIPs.",
                 "Verify the client config contains the server's current public key.",
                 "Confirm the Endpoint port matches the server's ListenPort and UDP is allowed.",
                 "Check the system clock — WireGuard rejects handshakes with large clock skew."], ["tunnel", "endpoint"])
        else:
            add("tunnel_down", "critical", "VPN tunnel is down",
                tunnel.get("message", "The tunnel interface is not up."),
                {"wireguard": ["Activate the tunnel in the WireGuard app (Windows) or run `sudo wg-quick up <iface>` (Linux/macOS).",
                               "Check the WireGuard log for handshake errors."],
                 "openvpn": ["Connect from OpenVPN GUI / OpenVPN Connect, or run `sudo openvpn --config <file>`.",
                             "Check the OpenVPN log for TLS or auth errors."]}.get(vpn_type,
                ["Connect from your VPN app.", "If it is connected but the adapter is still down, restart the VPN app's service."]),
                ["tunnel"])

    # 4. Tunnel up but traffic problems
    if tunnel_up and dns.get("status") == "fail":
        add("dns_failure", "critical", "DNS resolution fails while the tunnel is up",
            "The tunnel is connected but names cannot be resolved. Usually the DNS server pushed by the VPN is unreachable or not configured.",
            ["Check the `DNS =` line in the WireGuard config (or `dhcp-option DNS` for OpenVPN).",
             "Ensure the DNS server's IP is inside AllowedIPs so queries go through the tunnel.",
             "Inspect the active resolver: `resolvectl status` (Linux) / `scutil --dns` (macOS)."], ["dns"])
    elif not tunnel_up and dns.get("status") == "fail":
        add("host_dns_failure", "warning", "DNS resolution fails on this host",
            "Name resolution is failing even outside the tunnel, which points to a local network problem.",
            ["Check internet connectivity and /etc/resolv.conf.", "Try a public resolver (1.1.1.1) to rule out the local DNS server."], ["dns"])

    if latency.get("status") == "warn":
        add("high_latency", "warning", f"High tunnel latency ({latency.get('value')} ms)",
            "Round-trip time through the tunnel exceeds the configured threshold. Users will notice slow interactive traffic.",
            ["Compare with latency to the endpoint outside the tunnel to see if the overhead is the VPN or the path.",
             "Choose a geographically closer VPN server.",
             "Check server CPU load — encryption on an overloaded server adds latency."], ["latency"])

    if loss.get("status") in {"warn", "fail"} and tunnel_up and (loss.get("value") or 0) < 100:
        add("packet_loss", "warning" if loss["status"] == "warn" else "critical",
            f"Packet loss through the tunnel ({loss.get('value')}%)",
            "Packets are being dropped inside the tunnel. Common causes are MTU problems (fragmentation) or a congested link.",
            ["Lower the MTU: `MTU = 1380` in [Interface] (or `tun-mtu 1400` / `mssfix 1360` for OpenVPN).",
             "Test the underlying connection quality without the VPN.",
             "If using Wi-Fi, try a wired connection to rule out local loss."], ["packet_loss"])
    elif loss.get("status") == "fail" and tunnel_up:
        add("no_tunnel_traffic", "critical", "Tunnel is up but no traffic passes",
            "The interface is up but the peer inside the tunnel does not answer. Routing (AllowedIPs) or a server-side firewall is likely blocking traffic.",
            ["Check the in-tunnel peer IP is correct.", "Make sure AllowedIPs includes that IP.",
             "On the server, check IP forwarding and firewall rules for the tunnel interface."], ["latency", "packet_loss"])

    if stab.get("status") in {"warn", "fail"}:
        add("unstable", "warning" if stab["status"] == "warn" else "critical",
            f"Unstable connection ({stab.get('value')} drops in 24h)",
            "The tunnel has disconnected unexpectedly several times. Intermittent drops usually come from NAT timeouts, roaming between networks, or an overloaded server.",
            ["Set `PersistentKeepalive = 25` to keep NAT mappings alive.",
             "Check the server logs at the drop timestamps in Connection History.",
             "Reduce MTU if drops correlate with heavy traffic."], ["stability"], False)

    # 5. Informational
    if endpoint.get("status") == "warn":
        add("endpoint_probe_limited", "info", "Endpoint reachability could not be fully verified",
            endpoint.get("message", ""), ["Install `ping` (iputils) for ICMP probes, or rely on the tunnel handshake check."], ["endpoint"])
    if latency.get("status") != "skip" and latency.get("details", {}).get("via_tunnel") is False:
        add("no_peer_ip", "info", "Latency measured outside the tunnel",
            f"No in-tunnel peer IP is set, so latency is measured to {latency['details'].get('target')} over the default route. "
            "With a full-tunnel VPN that traffic still passes through the tunnel.",
            ["Edit the client and set the server's tunnel IP (e.g. 10.8.0.1 or 10.2.0.1) to measure inside the tunnel."], ["latency"], False)

    if latency.get("status") == "fail" and latency.get("details", {}).get("via_tunnel") is False:
        add("no_internet", "critical", "No internet connectivity from this host",
            f"Pings to {latency['details'].get('target')} get no reply, so the host itself is offline or ICMP is blocked.",
            ["Check Wi-Fi / Ethernet connectivity.", "Some networks block ping; try opening a website to confirm."], ["latency"], False)

    if not any(f.severity in {"critical", "warning"} for f in findings):
        if desired_up:
            findings.insert(0, Finding("all_good", "info", "No problems detected",
                                       "All health checks passed. The tunnel is up and responding normally.", [], [], sim))
        else:
            findings.insert(0, Finding("stopped", "info", "Tunnel intentionally stopped",
                                       "The tunnel is marked as down by the operator, so tunnel checks are skipped.",
                                       ["Use Connect to bring it back up."], ["tunnel"], sim))
    order = {"critical": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: order[f.severity])
    return findings


def to_dicts(findings: list[Finding]) -> list[dict]:
    return [asdict(f) for f in findings]
