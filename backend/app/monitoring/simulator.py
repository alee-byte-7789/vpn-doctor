"""SIMULATION MODE.

Used for clients whose `mode == "simulated"` so the dashboard can be
demonstrated on a machine without WireGuard/OpenVPN tunnels. Every result
produced here is tagged `source="simulated"` and shown as SIMULATED in the UI;
nothing in this module touches the network.

Scenarios model common real-world failure modes so the diagnostic engine has
something meaningful to analyse.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

SCENARIOS = {
    "healthy": "Stable tunnel, low latency",
    "high_latency": "Tunnel up but slow and lossy path",
    "flapping": "Tunnel drops intermittently",
    "endpoint_down": "VPN server unreachable",
    "dns_failure": "Tunnel up but DNS resolution through the tunnel fails",
    "misconfigured": "Broken client configuration prevents the tunnel",
}


@dataclass
class SimSample:
    tunnel_up: bool
    endpoint_reachable: bool
    endpoint_latency_ms: float | None
    dns_ok: bool
    dns_error: str | None
    latency_ms: float | None
    loss_pct: float | None
    handshake_age_s: int | None
    connect_error: str | None  # error a connect attempt would produce


def sample(scenario: str | None, desired_up: bool, rng: random.Random | None = None) -> SimSample:
    r = rng or random
    scenario = scenario or "healthy"
    endpoint_ok = scenario != "endpoint_down"
    ep_lat = round(r.uniform(18, 60), 1) if endpoint_ok else None

    connect_error = {
        "endpoint_down": "Handshake did not complete after 5 seconds (no response from server)",
        "misconfigured": "Configuration parsing failed: invalid key / missing AllowedIPs",
    }.get(scenario)

    up = desired_up and connect_error is None
    if up and scenario == "flapping" and r.random() < 0.4:
        up = False

    if not up:
        return SimSample(False, endpoint_ok, ep_lat, scenario != "dns_failure", None,
                         None, 100.0 if desired_up else None, None, connect_error)

    if scenario == "high_latency":
        lat, loss = round(r.uniform(190, 420), 1), round(r.choice([0, 2.5, 5, 7.5, 12.5]), 1)
    elif scenario == "flapping":
        lat, loss = round(r.uniform(40, 110), 1), round(r.choice([0, 0, 10, 20]), 1)
    else:
        lat, loss = round(r.uniform(12, 48), 1), 0.0

    dns_ok = scenario != "dns_failure"
    return SimSample(
        tunnel_up=True,
        endpoint_reachable=endpoint_ok,
        endpoint_latency_ms=ep_lat,
        dns_ok=dns_ok,
        dns_error=None if dns_ok else "[SIMULATED] Timeout querying tunnel DNS server 10.8.0.1",
        latency_ms=lat,
        loss_pct=loss,
        handshake_age_s=r.randint(5, 110),
        connect_error=None,
    )
