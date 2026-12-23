"""Unit tests for parsers, validators and the diagnostic engine."""
from pathlib import Path

from app.diagnostics.engine import diagnose
from app.monitoring import config_validator as cv
from app.monitoring.checks import ClientSnapshot, overall_status, run_checks
from app.monitoring.probes import parse_ping_output
from app.monitoring.wireguard import parse_dump

SAMPLES = Path(__file__).resolve().parent / "fixtures"

LINUX_PING = """PING 10.8.0.1 (10.8.0.1) 56(84) bytes of data.
--- 10.8.0.1 ping statistics ---
5 packets transmitted, 4 received, 20% packet loss, time 1203ms
rtt min/avg/max/mdev = 21.104/24.880/30.551/3.410 ms"""

WIN_PING = """Ping statistics for 10.8.0.1:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 20ms, Maximum = 31ms, Average = 25ms"""


def test_parse_linux_ping():
    r = parse_ping_output(LINUX_PING)
    assert (r.sent, r.received, r.loss_pct, r.avg_ms) == (5, 4, 20.0, 24.88)
    assert r.reachable


def test_parse_windows_ping():
    r = parse_ping_output(WIN_PING)
    assert (r.sent, r.received, r.loss_pct, r.avg_ms, r.max_ms) == (4, 4, 0.0, 25.0, 31.0)


def test_parse_wg_dump():
    dump = "privkey\tpubkey\t51820\toff\n" \
           "peerpub\t(none)\t203.0.113.5:51820\t10.8.0.0/24,192.168.1.0/24\t1700000000\t1234\t5678\t25\n"
    st = parse_dump(dump)
    assert st.listen_port == 51820
    assert st.peers[0].endpoint == "203.0.113.5:51820"
    assert st.peers[0].allowed_ips == ["10.8.0.0/24", "192.168.1.0/24"]
    assert st.peers[0].rx_bytes == 1234


def test_valid_wireguard_config():
    r = cv.validate_wireguard(str(SAMPLES / "wg-branch-lahore.conf"))
    assert not r.errors
    assert r.summary["endpoint_host"] == "vpn-lhr.example.net"
    assert r.summary["endpoint_port"] == 51820


def test_broken_wireguard_config():
    r = cv.validate_wireguard(str(SAMPLES / "wg-staging-broken.conf"))
    codes = {i.code for i in r.errors}
    assert {"invalid_private_key", "invalid_address", "invalid_endpoint",
            "missing_allowed_ips", "invalid_keepalive"} <= codes


def test_missing_config_file():
    r = cv.validate("wireguard", "/nonexistent/wg9.conf")
    assert not r.exists and r.errors[0].code == "missing_file"


def test_openvpn_config(tmp_path):
    good = cv.validate_openvpn(str(SAMPLES / "ovpn-backup-dc.ovpn"))
    assert not good.errors, good.issues
    bad = tmp_path / "bad.ovpn"
    bad.write_text("client\ndev tun\ncipher BF-CBC\ncomp-lzo\nca missing-ca.crt\n")
    codes = {i.code for i in cv.validate_openvpn(str(bad)).issues}
    assert {"no_remote", "ca_not_found", "weak_cipher", "compression", "no_server_verification"} <= codes


def _snap(**kw):
    base = dict(id="t", name="t", vpn_type="wireguard", mode="simulated", interface="wg0",
                config_path=str(SAMPLES / "wg-branch-lahore.conf"), endpoint_host="vpn.example.net",
                endpoint_port=51820, tunnel_peer_ip="10.8.0.1", dns_test_host="example.com",
                sim_scenario="healthy", desired_state="up")
    base.update(kw)
    return ClientSnapshot(**base)


def test_simulated_results_are_labelled():
    suite = run_checks(_snap())
    assert suite.simulated
    by = {r["key"]: r for r in suite.results}
    assert by["tunnel"]["source"] == "simulated"
    assert by["config"]["source"] == "real"  # config validation is always real
    assert by["stability"]["source"] == "history"


def test_diagnose_endpoint_down():
    suite = run_checks(_snap(sim_scenario="endpoint_down", vpn_type="openvpn",
                             config_path=str(SAMPLES / "ovpn-backup-dc.ovpn")))
    codes = [f.code for f in diagnose(suite.results, "openvpn")]
    assert codes[0] == "endpoint_unreachable"
    assert overall_status(suite.results) == "critical"


def test_diagnose_dns_failure():
    suite = run_checks(_snap(sim_scenario="dns_failure"))
    assert "dns_failure" in [f.code for f in diagnose(suite.results, "wireguard")]


def test_diagnose_high_latency():
    suite = run_checks(_snap(sim_scenario="high_latency"))
    assert "high_latency" in [f.code for f in diagnose(suite.results, "wireguard")]


def test_diagnose_healthy():
    suite = run_checks(_snap())
    findings = diagnose(suite.results, "wireguard")
    assert findings[0].code == "all_good"


def test_real_mode_missing_interface_is_not_simulated():
    suite = run_checks(_snap(mode="real", interface="vpndoc-none0", config_path=None,
                             endpoint_host=None, tunnel_peer_ip=None, sim_scenario=None))
    assert not suite.simulated
    assert all(r["source"] != "simulated" for r in suite.results)
    assert {r["key"]: r for r in suite.results}["tunnel"]["status"] == "fail"
    assert not suite.observation.tunnel_up
