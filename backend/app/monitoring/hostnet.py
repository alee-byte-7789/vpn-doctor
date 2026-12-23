"""Real network adapters on the host this backend runs on.

Lists every interface with its status, addresses and byte counters, and
recognises VPN adapters (WireGuard, OpenVPN/TAP, Wintun, Cloudflare WARP,
Tailscale, ProtonVPN, NordLynx, corporate VPN clients, ...).

- Windows: one PowerShell call (Get-NetAdapter / Get-NetIPAddress /
  Get-NetAdapterStatistics). PowerShell is Microsoft-signed, so it runs
  under Smart App Control.
- Linux: /sys/class/net plus an ioctl for IPv4 addresses (no `ip` needed).
- macOS: `ifconfig` + `netstat -ibn`.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import socket
import struct
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field

from .probes import SYSTEM

log = logging.getLogger("vpndoctor.hostnet")


@dataclass
class HostInterface:
    name: str
    description: str = ""
    kind: str = "other"  # vpn | wifi | ethernet | loopback | virtual | other
    vpn_brand: str | None = None  # e.g. "WireGuard", "Cloudflare WARP"
    vpn_type: str | None = None  # wireguard | openvpn | other (only for kind == vpn)
    up: bool = False
    addresses: list[str] = field(default_factory=list)
    rx_bytes: int | None = None
    tx_bytes: int | None = None
    mac: str | None = None
    link_speed: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------- classify

# Adapters that look like tunnels but are OS plumbing, not VPNs.
_NOT_VPN = re.compile(r"teredo|isatap|6to4|ip-https|pseudo|loopback|kernel debug|wan miniport", re.I)
_VIRTUAL = re.compile(r"hyper-v|vethernet|vmware|virtualbox|vbox|docker|wsl|bluetooth|^veth|^br-|^virbr|^ifb\d|^dummy", re.I)
_WIFI = re.compile(r"wi-?fi|wireless|802\.11|wlan|^wl", re.I)
_BRANDS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"wireguard|^wg\d*$|^wg[-_]", re.I), "WireGuard", "wireguard"),
    (re.compile(r"openvpn|ovpn|tap-windows|^tap\d", re.I), "OpenVPN", "openvpn"),
    (re.compile(r"cloudflare|warp", re.I), "Cloudflare WARP", "other"),
    (re.compile(r"tailscale", re.I), "Tailscale", "other"),
    (re.compile(r"proton", re.I), "ProtonVPN", "other"),
    (re.compile(r"nordlynx|nordvpn", re.I), "NordVPN", "other"),
    (re.compile(r"mullvad", re.I), "Mullvad", "other"),
    (re.compile(r"expressvpn", re.I), "ExpressVPN", "other"),
    (re.compile(r"surfshark", re.I), "Surfshark", "other"),
    (re.compile(r"zerotier|^zt", re.I), "ZeroTier", "other"),
    (re.compile(r"anyconnect|cisco", re.I), "Cisco AnyConnect", "other"),
    (re.compile(r"fortinet|forticlient", re.I), "FortiClient", "other"),
    (re.compile(r"globalprotect|pangp", re.I), "GlobalProtect", "other"),
    (re.compile(r"wintun", re.I), "VPN (Wintun)", "other"),
    (re.compile(r"^tun\d|^utun\d", re.I), "OpenVPN", "openvpn"),
    (re.compile(r"\bvpn\b|^ppp\d|ipsec|l2tp|sstp|ikev2", re.I), "VPN", "other"),
]


def classify(name: str, description: str = "", linux_devtype: str | None = None) -> tuple[str, str | None, str | None]:
    """Return (kind, vpn_brand, vpn_type)."""
    text = f"{name} {description}"
    if linux_devtype == "wireguard":
        return "vpn", "WireGuard", "wireguard"
    if name == "lo" or "loopback" in text.lower():
        return "loopback", None, None
    if _NOT_VPN.search(text):
        return "virtual", None, None
    if True:
        for pat, brand, vtype in _BRANDS:
            if pat.search(name) or (description and pat.search(description)):
                return "vpn", brand, vtype
    if _VIRTUAL.search(name) or _VIRTUAL.search(description):
        return "virtual", None, None
    if _WIFI.search(name) or _WIFI.search(description):
        return "wifi", None, None
    if re.search(r"ethernet|^eth\d|^en[opsx]|^en\d|realtek|intel.*connection|gbe|lan", text, re.I):
        return "ethernet", None, None
    return "other", None, None


# ---------------------------------------------------------------- Windows

_PS_LIST = r"""
$ErrorActionPreference = 'SilentlyContinue'
$ips = @(Get-NetIPAddress)
$st = @{}
foreach ($s in @(Get-NetAdapterStatistics)) { $st[$s.Name] = $s }
$out = foreach ($a in @(Get-NetAdapter)) {
  $s = $st[$a.Name]
  [pscustomobject]@{
    name = $a.Name; desc = $a.InterfaceDescription; status = "$($a.Status)"; mac = $a.MacAddress;
    speed = "$($a.LinkSpeed)";
    addrs = @($ips | Where-Object { $_.InterfaceIndex -eq $a.ifIndex } | ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" });
    rx = if ($s) { [int64]$s.ReceivedBytes } else { $null };
    tx = if ($s) { [int64]$s.SentBytes } else { $null }
  }
}
ConvertTo-Json -InputObject @($out) -Compress -Depth 3
"""

_PS_STATS = r"""
$ErrorActionPreference = 'SilentlyContinue'
ConvertTo-Json -InputObject @(Get-NetAdapterStatistics | Select-Object Name, ReceivedBytes, SentBytes) -Compress
"""


def _powershell(script: str, timeout: int = 15) -> object:
    exe = "powershell.exe"
    proc = subprocess.run(
        [exe, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    out = proc.stdout.strip()
    if not out:
        raise RuntimeError(proc.stderr.strip() or "PowerShell returned no output")
    return json.loads(out)


def _list_windows() -> list[HostInterface]:
    rows = _powershell(_PS_LIST)
    result = []
    for r in rows if isinstance(rows, list) else [rows]:
        name, desc = r.get("name") or "", r.get("desc") or ""
        kind, brand, vtype = classify(name, desc)
        addrs = [a for a in (r.get("addrs") or []) if not a.lower().startswith(("fe80", "169.254"))]
        result.append(HostInterface(
            name=name, description=desc, kind=kind, vpn_brand=brand, vpn_type=vtype,
            up=str(r.get("status", "")).lower() == "up", addresses=addrs,
            rx_bytes=r.get("rx"), tx_bytes=r.get("tx"), mac=r.get("mac") or None,
            link_speed=r.get("speed") or None,
        ))
    return result


def _counters_windows() -> dict[str, tuple[int, int]]:
    rows = _powershell(_PS_STATS, timeout=10)
    return {r["Name"]: (int(r["ReceivedBytes"]), int(r["SentBytes"]))
            for r in (rows if isinstance(rows, list) else [rows]) if r and r.get("Name")}


# ------------------------------------------------------------------ Linux

def _ipv4_linux(name: str) -> list[str]:
    try:
        import fcntl  # Linux/macOS only
    except ImportError:
        return []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        req = struct.pack("256s", name[:15].encode())
        addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])  # SIOCGIFADDR
        mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])  # SIOCGIFNETMASK
        prefix = ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
        return [f"{addr}/{prefix}"]
    except OSError:
        return []
    finally:
        s.close()


def _read(path: str) -> str | None:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _list_linux() -> list[HostInterface]:
    base = "/sys/class/net"
    result = []
    for name in sorted(os.listdir(base)):
        p = f"{base}/{name}"
        devtype = None
        uevent = _read(f"{p}/uevent") or ""
        if m := re.search(r"DEVTYPE=(\w+)", uevent):
            devtype = m.group(1)
        if os.path.isdir(f"{p}/wireless"):
            devtype = devtype or "wlan"
        kind, brand, vtype = classify(name, devtype or "", devtype)
        if kind == "other" and os.path.exists(f"{p}/tun_flags"):
            kind, brand, vtype = "vpn", "OpenVPN", "openvpn"
        state = _read(f"{p}/operstate")
        flags = int(_read(f"{p}/flags") or "0", 16)
        rx, tx = _read(f"{p}/statistics/rx_bytes"), _read(f"{p}/statistics/tx_bytes")
        result.append(HostInterface(
            name=name, description=devtype or "", kind=kind, vpn_brand=brand, vpn_type=vtype,
            # tun/wg devices report "unknown"; use the IFF_UP flag instead
            up=state == "up" or (state == "unknown" and bool(flags & 0x1)),
            addresses=_ipv4_linux(name),
            rx_bytes=int(rx) if rx and rx.isdigit() else None,
            tx_bytes=int(tx) if tx and tx.isdigit() else None,
            mac=_read(f"{p}/address"),
        ))
    return result


def _counters_linux() -> dict[str, tuple[int, int]]:
    out = {}
    for name in os.listdir("/sys/class/net"):
        rx = _read(f"/sys/class/net/{name}/statistics/rx_bytes")
        tx = _read(f"/sys/class/net/{name}/statistics/tx_bytes")
        if rx and tx and rx.isdigit() and tx.isdigit():
            out[name] = (int(rx), int(tx))
    return out


# ------------------------------------------------------------------ macOS

def _counters_macos() -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    text = subprocess.run(["netstat", "-ibn"], capture_output=True, text=True, timeout=5).stdout
    for line in text.splitlines()[1:]:
        p = line.split()
        if len(p) >= 10 and p[2].startswith("<Link"):
            try:
                out[p[0]] = (int(p[6]), int(p[9]))
            except ValueError:
                pass
    return out


def _list_macos() -> list[HostInterface]:
    text = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
    counters = _counters_macos()
    result, cur = [], None
    for line in text.splitlines():
        if line and not line[0].isspace():
            name = line.split(":", 1)[0]
            kind, brand, vtype = classify(name)
            cur = HostInterface(name=name, kind=kind, vpn_brand=brand, vpn_type=vtype, up="<UP" in line)
            rx_tx = counters.get(name)
            if rx_tx:
                cur.rx_bytes, cur.tx_bytes = rx_tx
            result.append(cur)
        elif cur and (m := re.search(r"inet (\d+\.\d+\.\d+\.\d+)", line)):
            cur.addresses.append(m.group(1))
        elif cur and "status: active" in line:
            cur.up = True
    return result


# ------------------------------------------------------------------ public

_cache: tuple[float, list[HostInterface]] | None = None
_lock = threading.Lock()
CACHE_TTL = 4.0


def list_interfaces(max_age: float = CACHE_TTL) -> list[HostInterface]:
    """All interfaces on this host (cached for a few seconds)."""
    global _cache
    with _lock:
        if _cache and time.monotonic() - _cache[0] < max_age:
            return _cache[1]
        try:
            if SYSTEM == "Windows":
                data = _list_windows()
            elif SYSTEM == "Darwin":
                data = _list_macos()
            else:
                data = _list_linux()
        except Exception as exc:  # never break checks because listing failed
            log.warning("interface_listing_failed", extra={"error": str(exc)})
            data = _cache[1] if _cache else []
        _cache = (time.monotonic(), data)
        return data


def read_counters() -> dict[str, tuple[int, int]]:
    """Fast byte counters {name: (rx, tx)} for the traffic sampler."""
    if SYSTEM == "Windows":
        return _counters_windows()
    if SYSTEM == "Darwin":
        return _counters_macos()
    return _counters_linux()


def find(name: str) -> HostInterface | None:
    for i in list_interfaces():
        if i.name == name:
            return i
    return None
