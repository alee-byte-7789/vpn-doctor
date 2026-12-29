"""Health-check suite. `run_checks` executes every check for one client and
returns structured results. Real clients use real probes; simulated clients
use the simulator (and are tagged as such). Config validation always runs for
real against the file on disk."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..config import settings
from . import config_validator, openvpn, probes, simulator, wireguard


@dataclass
class ClientSnapshot:
    """Plain copy of the client row so checks can run in a worker thread."""
    id: str
    name: str
    vpn_type: str
    mode: str
    interface: str
    config_path: str | None
    endpoint_host: str | None
    endpoint_port: int | None
    tunnel_peer_ip: str | None
    dns_test_host: str
    sim_scenario: str | None
    desired_state: str
    disconnects_24h: int = 0


@dataclass
class Observation:
    tunnel_up: bool
    local_address: str | None = None
    latency_ms: float | None = None
    loss_pct: float | None = None
    error: str | None = None


@dataclass
class SuiteResult:
    results: list[dict]
    observation: Observation
    simulated: bool
    duration_ms: float
    config_report: dict | None = None
    extra: dict = field(default_factory=dict)


def _result(key, name, status, source, message, value=None, unit=None, details=None, ms=0.0):
    return {
        "key": key, "name": name, "status": status, "source": source, "message": message,
        "value": value, "unit": unit, "details": details or {}, "duration_ms": round(ms, 1),
    }


def _timed(fn, *a, **kw):
    t = time.perf_counter()
    out = fn(*a, **kw)
    return out, (time.perf_counter() - t) * 1000


# ------------------------------------------------------------------ shared

def _config_check(c: ClientSnapshot) -> tuple[dict, config_validator.ConfigReport | None]:
    if not c.config_path:
        return _result("config", "Configuration", "skip", "real",
                       "No config file path set for this client"), None
    report, ms = _timed(config_validator.validate, c.vpn_type, c.config_path)
    if report.errors:
        status, msg = "fail", f"{len(report.errors)} error(s), {len(report.warnings)} warning(s) in {report.path}"
    elif report.warnings:
        status, msg = "warn", f"{len(report.warnings)} warning(s) in {report.path}"
    else:
        status, msg = "pass", f"Config valid ({report.path})"
    return _result("config", "Configuration", status, "real", msg,
                   value=len(report.errors), details=report.to_dict(), ms=ms), report


def _stability_check(c: ClientSnapshot) -> dict:
    n = c.disconnects_24h
    status = "pass" if n == 0 else "warn" if n < 3 else "fail"
    msg = "No unexpected disconnects in the last 24h" if n == 0 else f"{n} unexpected disconnect(s) in the last 24h"
    return _result("stability", "Connection stability", status, "history", msg, value=n, unit="drops/24h")


def _latency_results(source, up, lat, loss, extra_details=None, skip_reason=None):
    if skip_reason:
        return [
            _result("latency", "Latency", "skip", source, skip_reason),
            _result("packet_loss", "Packet loss", "skip", source, skip_reason),
        ]
    if not up or lat is None:
        return [
            _result("latency", "Latency", "fail", source, "No replies through the tunnel", unit="ms",
                    details=extra_details),
            _result("packet_loss", "Packet loss", "fail", source, "100% packet loss", value=100.0, unit="%",
                    details=extra_details),
        ]
    lat_status = "warn" if lat > settings.latency_warn_ms else "pass"
    loss = loss or 0.0
    loss_status = "fail" if loss >= 50 else "warn" if loss > settings.loss_warn_pct else "pass"
    return [
        _result("latency", "Latency", lat_status, source,
                f"Average round-trip {lat:.1f} ms" + (f" (above {settings.latency_warn_ms:.0f} ms threshold)" if lat_status == "warn" else ""),
                value=lat, unit="ms", details=extra_details),
        _result("packet_loss", "Packet loss", loss_status, source, f"{loss:.1f}% packet loss",
                value=loss, unit="%", details=extra_details),
    ]


# -------------------------------------------------------------- simulated

def _run_simulated(c: ClientSnapshot) -> SuiteResult:
    start = time.perf_counter()
    s = simulator.sample(c.sim_scenario, c.desired_state == "up")
    src = "simulated"
    results: list[dict] = []

    if s.tunnel_up:
        results.append(_result("tunnel", "Tunnel availability", "pass", src,
                               f"[SIMULATED] {c.interface} up, last handshake {s.handshake_age_s}s ago",
                               value=s.handshake_age_s, unit="s"))
    elif c.desired_state != "up":
        results.append(_result("tunnel", "Tunnel availability", "skip", src,
                               "[SIMULATED] Tunnel intentionally stopped"))
    else:
        results.append(_result("tunnel", "Tunnel availability", "fail", src,
                               f"[SIMULATED] {c.interface} is down" + (f": {s.connect_error}" if s.connect_error else "")))

    host = c.endpoint_host or "?"
    if s.endpoint_reachable:
        results.append(_result("endpoint", "Endpoint reachability", "pass", src,
                               f"[SIMULATED] {host} reachable ({s.endpoint_latency_ms} ms)",
                               value=s.endpoint_latency_ms, unit="ms"))
    else:
        results.append(_result("endpoint", "Endpoint reachability", "fail", src,
                               f"[SIMULATED] {host} not responding (100% loss)", value=None, unit="ms"))

    if not s.tunnel_up:
        results.append(_result("dns", "DNS resolution", "skip", src, "Tunnel down — DNS via tunnel not tested"))
    elif s.dns_ok:
        results.append(_result("dns", "DNS resolution", "pass", src, f"[SIMULATED] {c.dns_test_host} resolved"))
    else:
        results.append(_result("dns", "DNS resolution", "fail", src, s.dns_error or "DNS failed"))

    skip = "Tunnel intentionally stopped" if c.desired_state != "up" else None
    results += _latency_results(src, s.tunnel_up, s.latency_ms, s.loss_pct, skip_reason=skip)

    cfg, report = _config_check(c)
    results.append(cfg)
    results.append(_stability_check(c))

    local = report.summary.get("address") if report else None
    return SuiteResult(
        results=results,
        observation=Observation(s.tunnel_up, local, s.latency_ms, s.loss_pct, s.connect_error),
        simulated=True,
        duration_ms=(time.perf_counter() - start) * 1000,
        config_report=report.to_dict() if report else None,
    )


# ------------------------------------------------------------------- real

def _tunnel_check_wireguard(c: ClientSnapshot) -> tuple[dict, bool, str | None]:
    wg, ms = _timed(wireguard.show, c.interface)
    iface = probes.interface_info(c.interface)
    local = iface.addresses[0] if iface.addresses else None

    if not wg.available:
        # Can't query WireGuard state; fall back to interface presence.
        if iface.exists:
            return _result("tunnel", "Tunnel availability", "warn", "real",
                           f"{c.interface} exists but handshake could not be verified: {wg.error}",
                           details={"wg_error": wg.error}, ms=ms), True, local
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"Interface {c.interface} not found. {wg.error or ''}".strip(),
                       details={"wg_error": wg.error, "wg_missing": "not installed" in (wg.error or "")}, ms=ms), False, local
    if not wg.interface_found:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       wg.error or f"Interface {c.interface} does not exist", ms=ms), False, local
    ages = [p.handshake_age for p in wg.peers if p.handshake_age is not None]
    details = {"peers": len(wg.peers), "listen_port": wg.listen_port,
               "rx_bytes": sum(p.rx_bytes for p in wg.peers), "tx_bytes": sum(p.tx_bytes for p in wg.peers)}
    if not wg.peers:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"{c.interface} is up but has no peers configured", details=details, ms=ms), False, local
    if not ages:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"{c.interface} exists but no handshake has ever completed", details=details, ms=ms), False, local
    age = min(ages)
    details["handshake_age_s"] = age
    if age > settings.wg_handshake_timeout:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"Last handshake {age}s ago (> {settings.wg_handshake_timeout}s) — tunnel is stale",
                       value=age, unit="s", details=details, ms=ms), False, local
    return _result("tunnel", "Tunnel availability", "pass", "real",
                   f"{c.interface} up, last handshake {age}s ago", value=age, unit="s",
                   details=details, ms=ms), True, local


def _tunnel_check_openvpn(c: ClientSnapshot) -> tuple[dict, bool, str | None]:
    st, ms = _timed(openvpn.status, c.interface)
    details = {"binary_installed": st.binary_installed, "process_running": st.process_running,
               "addresses": st.addresses}
    local = st.addresses[0] if st.addresses else None
    if st.interface_found and st.interface_up is not False and st.addresses:
        return _result("tunnel", "Tunnel availability", "pass", "real",
                       f"{c.interface} up with address {local}", details=details, ms=ms), True, local
    if st.interface_found:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"{c.interface} exists but is down or has no IP address assigned",
                       details=details, ms=ms), False, local
    reason = "OpenVPN is not installed on this host" if not st.binary_installed else (
        "no OpenVPN process is running" if st.process_running is False else "interface not present")
    details["ovpn_missing"] = not st.binary_installed
    return _result("tunnel", "Tunnel availability", "fail", "real",
                   f"Interface {c.interface} not found — {reason}", details=details, ms=ms), False, local


def _tunnel_check_generic(c: ClientSnapshot) -> tuple[dict, bool, str | None]:
    iface, ms = _timed(probes.interface_info, c.interface)
    local = iface.addresses[0] if iface.addresses else None
    details = {"addresses": iface.addresses}
    if not iface.exists:
        return _result("tunnel", "Tunnel availability", "fail", "real",
                       f"VPN adapter '{c.interface}' not found on this host", details=details, ms=ms), False, local
    if iface.up and iface.addresses:
        return _result("tunnel", "Tunnel availability", "pass", "real",
                       f"Adapter '{c.interface}' up with address {local}", details=details, ms=ms), True, local
    reason = "is disconnected" if not iface.up else "is up but has no IP address"
    return _result("tunnel", "Tunnel availability", "fail", "real",
                   f"Adapter '{c.interface}' {reason}", details=details, ms=ms), False, local


def _endpoint_check(c: ClientSnapshot, host: str | None, port: int | None, proto: str, tunnel_up: bool) -> dict:
    if not host:
        return _result("endpoint", "Endpoint reachability", "skip", "real", "No remote endpoint configured")
    start = time.perf_counter()
    details: dict = {"host": host, "port": port, "proto": proto}
    if not probes.is_ip(host):
        dns = probes.resolve(host)
        details["resolved"] = dns.addresses
        if not dns.ok:
            return _result("endpoint", "Endpoint reachability", "fail", "real",
                           f"Cannot resolve VPN server hostname {host}: {dns.error}",
                           details={**details, "dns_error": dns.error, "resolve_failed": True},
                           ms=(time.perf_counter() - start) * 1000)
    ping = probes.icmp_ping(host, count=3)
    if ping.method == "none" and proto.startswith("tcp") and port:
        ping = probes.tcp_ping(host, port)
    details.update(method=ping.method, loss_pct=ping.loss_pct)
    ms = (time.perf_counter() - start) * 1000
    if ping.reachable:
        return _result("endpoint", "Endpoint reachability", "pass", "real",
                       f"{host} reachable via {ping.method.upper()} ({ping.avg_ms:.1f} ms)",
                       value=ping.avg_ms, unit="ms", details=details, ms=ms)
    if ping.method == "none":
        return _result("endpoint", "Endpoint reachability", "warn", "real",
                       f"Could not test {host}: {ping.error}; {proto.upper()} cannot be probed without a handshake",
                       details={**details, "probe_unavailable": True}, ms=ms)
    # ICMP is often filtered by VPN servers. If the tunnel is up the server is clearly reachable.
    status = "warn" if tunnel_up else "fail"
    return _result("endpoint", "Endpoint reachability", status, "real",
                   f"{host} did not answer {ping.method.upper()} probes ({ping.error or 'no reply'})"
                   + (" — tunnel is up, so ICMP is probably filtered" if tunnel_up else ""),
                   details={**details, "error": ping.error}, ms=ms)


def _run_real(c: ClientSnapshot) -> SuiteResult:
    start = time.perf_counter()
    results: list[dict] = []

    cfg, report = _config_check(c)
    summary = report.summary if report else {}

    tunnel_fn = {"wireguard": _tunnel_check_wireguard, "openvpn": _tunnel_check_openvpn}.get(
        c.vpn_type, _tunnel_check_generic)
    tunnel, up, local = tunnel_fn(c)
    if c.desired_state != "up" and not up:
        tunnel = _result("tunnel", "Tunnel availability", "skip", "real",
                         f"Tunnel intentionally stopped ({tunnel['message']})", details=tunnel["details"])
    results.append(tunnel)

    host = c.endpoint_host or summary.get("endpoint_host")
    port = c.endpoint_port or summary.get("endpoint_port")
    proto = "udp" if c.vpn_type == "wireguard" else str(summary.get("proto", "udp"))
    results.append(_endpoint_check(c, host, port, proto, up))

    dns, ms = _timed(probes.resolve, c.dns_test_host)
    if dns.ok:
        results.append(_result("dns", "DNS resolution", "pass", "real",
                               f"{c.dns_test_host} → {', '.join(dns.addresses[:3])} in {dns.duration_ms:.0f} ms",
                               value=dns.duration_ms, unit="ms", details={"addresses": dns.addresses}, ms=ms))
    else:
        results.append(_result("dns", "DNS resolution", "fail", "real",
                               f"Failed to resolve {c.dns_test_host}: {dns.error}",
                               details={"error": dns.error}, ms=ms))

    lat = loss = None
    # Through-tunnel latency when the peer's tunnel IP is known; otherwise the
    # real path latency to a public target over the default route.
    target = c.tunnel_peer_ip or settings.latency_fallback_target
    via_tunnel = bool(c.tunnel_peer_ip)
    if via_tunnel and not up:
        reason = "Tunnel intentionally stopped" if c.desired_state != "up" else "Tunnel is down"
        results += _latency_results("real", up, None, None, skip_reason=reason)
    else:
        ping, ms = _timed(probes.icmp_ping, target, 5)
        lat, loss = ping.avg_ms, ping.loss_pct
        info = {"target": target, "via_tunnel": via_tunnel, "sent": ping.sent, "received": ping.received,
                "min_ms": ping.min_ms, "max_ms": ping.max_ms, "error": ping.error}
        if ping.method == "none":
            results += _latency_results("real", up, None, None, skip_reason=ping.error)
        else:
            res = _latency_results("real", ping.reachable, lat, loss, extra_details=info)
            if not via_tunnel:
                for r in res:
                    r["message"] += f" (to {target} via default route — set an in-tunnel peer IP to measure inside the tunnel)"
            results += res

    results.append(cfg)
    results.append(_stability_check(c))

    return SuiteResult(
        results=results,
        observation=Observation(up, local or summary.get("address"), lat, loss,
                                None if up else tunnel["message"]),
        simulated=False,
        duration_ms=(time.perf_counter() - start) * 1000,
        config_report=report.to_dict() if report else None,
    )


def run_checks(c: ClientSnapshot) -> SuiteResult:
    return _run_simulated(c) if c.mode == "simulated" else _run_real(c)


def overall_status(results: list[dict]) -> str:
    statuses = {r["status"] for r in results}
    if "fail" in statuses:
        return "critical"
    if "warn" in statuses:
        return "warning"
    return "healthy"
