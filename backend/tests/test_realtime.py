"""Host interface discovery, live traffic and real-only mode."""
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.monitoring import hostnet
from app.monitoring.checks import ClientSnapshot, run_checks
from app.services import discovery, traffic


@pytest.mark.parametrize("name,desc,expected", [
    ("wg-office", "WireGuard Tunnel", ("vpn", "WireGuard", "wireguard")),
    ("Ethernet 3", "TAP-Windows Adapter V9", ("vpn", "OpenVPN", "openvpn")),
    ("CloudflareWARP", "Cloudflare WARP Interface Tunnel", ("vpn", "Cloudflare WARP", "other")),
    ("ProtonVPN", "ProtonVPN TUN", ("vpn", "ProtonVPN", "other")),
    ("Wi-Fi", "Intel(R) Wi-Fi 6 AX201 160MHz", ("wifi", None, None)),
    ("Ethernet", "Realtek PCIe GbE Family Controller", ("ethernet", None, None)),
    ("vEthernet (WSL)", "Hyper-V Virtual Ethernet Adapter", ("virtual", None, None)),
    ("Teredo Tunneling Pseudo-Interface", "", ("virtual", None, None)),
])
def test_classify_windows_adapters(name, desc, expected):
    assert hostnet.classify(name, desc) == expected


def test_lists_real_interfaces():
    ifaces = hostnet.list_interfaces(0)
    assert ifaces and all(i.name for i in ifaces)
    assert any(i.kind == "loopback" for i in ifaces) or any(i.up for i in ifaces)


def test_traffic_rates_from_real_counters():
    traffic._sample()
    traffic._sample()
    snap = traffic.snapshot()
    assert snap, "expected at least one interface with counters"
    assert all(v["rx_bps"] >= 0 and v["tx_bps"] >= 0 for v in snap.values())


def _snap(**kw):
    base = dict(id="x", name="x", vpn_type="other", mode="real", interface="lo", config_path=None,
                endpoint_host=None, endpoint_port=None, tunnel_peer_ip=None, dns_test_host="localhost",
                sim_scenario=None, desired_state="up")
    base.update(kw)
    return ClientSnapshot(**base)


def test_generic_adapter_check_is_real():
    suite = run_checks(_snap())
    by = {r["key"]: r for r in suite.results}
    assert not suite.simulated
    assert by["tunnel"]["status"] == "pass"  # loopback is up with 127.0.0.1
    assert by["latency"]["details"].get("target") == settings.latency_fallback_target or by["latency"]["status"] == "skip"


def test_missing_adapter_fails():
    suite = run_checks(_snap(interface="NoSuchAdapter 9"))
    assert {r["key"]: r for r in suite.results}["tunnel"]["status"] == "fail"


def test_simulation_disabled_rejects_and_purges(monkeypatch):
    with TestClient(app) as client:
        r = client.post("/api/clients", json={"name": "Sim X", "vpn_type": "wireguard", "mode": "simulated",
                                              "interface": "wg9", "sim_scenario": "healthy"})
        assert r.status_code == 201
        object.__setattr__(settings, "enable_simulation", False)
        try:
            bad = client.post("/api/clients", json={"name": "Sim Y", "vpn_type": "wireguard",
                                                    "mode": "simulated", "interface": "wg8"})
            assert bad.status_code == 422
            assert discovery.purge_simulated() >= 1
            assert all(c["mode"] == "real" for c in client.get("/api/clients").json())
        finally:
            object.__setattr__(settings, "enable_simulation", True)


def test_interfaces_endpoint_and_windows_names():
    with TestClient(app) as client:
        data = client.get("/api/interfaces").json()
        assert isinstance(data, list) and data and "kind" in data[0]
        r = client.post("/api/clients", json={"name": "Spaced", "vpn_type": "other", "interface": "Local Area Connection* 3"})
        assert r.status_code == 201, r.text
        assert client.post("/api/clients", json={"name": "Bad", "vpn_type": "other", "interface": "-x"}).status_code == 422
