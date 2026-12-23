"""Low-level network probes. Every function here does real work on the host
(subprocess / sockets) — no simulation lives in this module."""
from __future__ import annotations

import ipaddress
import platform
import re
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass, field

SYSTEM = platform.system()


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None


@dataclass
class PingResult:
    reachable: bool
    method: str  # icmp | tcp | none
    sent: int = 0
    received: int = 0
    loss_pct: float | None = None
    avg_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None
    error: str | None = None
    samples: list[float] = field(default_factory=list)


_LOSS_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*(?:packet\s*)?loss", re.I)
_UNIX_RTT_RE = re.compile(r"=\s*([\d.]+)/([\d.]+)/([\d.]+)")
_WIN_RTT_RE = re.compile(r"Minimum = (\d+)ms, Maximum = (\d+)ms, Average = (\d+)ms", re.I)
_TX_RX_RE = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received", re.I)
_WIN_TX_RX_RE = re.compile(r"Sent = (\d+), Received = (\d+)", re.I)


def parse_ping_output(output: str) -> PingResult:
    """Parse Linux / macOS / Windows ping summary output."""
    sent = received = 0
    if m := _TX_RX_RE.search(output) or _WIN_TX_RX_RE.search(output):
        sent, received = int(m.group(1)), int(m.group(2))
    loss = None
    if m := _LOSS_RE.search(output):
        loss = float(m.group(1))
    elif sent:
        loss = round(100 * (sent - received) / sent, 1)
    mn = avg = mx = None
    if m := _UNIX_RTT_RE.search(output):
        mn, avg, mx = (float(x) for x in m.groups())
    elif m := _WIN_RTT_RE.search(output):
        mn, mx, avg = (float(x) for x in m.groups())
    return PingResult(
        reachable=received > 0,
        method="icmp",
        sent=sent,
        received=received,
        loss_pct=loss,
        avg_ms=avg,
        min_ms=mn,
        max_ms=mx,
    )


def icmp_ping(host: str, count: int = 4, timeout_s: int = 2) -> PingResult:
    """Ping via the system `ping` binary (no root needed)."""
    if not tool_available("ping"):
        return PingResult(False, "none", error="`ping` binary not found on this host")
    if SYSTEM == "Windows":
        cmd = ["ping", "-n", str(count), "-w", str(timeout_s * 1000), host]
    elif SYSTEM == "Darwin":
        cmd = ["ping", "-c", str(count), "-W", str(timeout_s * 1000), "-i", "0.3", host]
    else:
        cmd = ["ping", "-c", str(count), "-W", str(timeout_s), "-i", "0.3", host]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=count * timeout_s + 5
        )
    except subprocess.TimeoutExpired:
        return PingResult(False, "icmp", sent=count, loss_pct=100.0, error="ping timed out")
    except OSError as exc:
        return PingResult(False, "icmp", error=str(exc))
    result = parse_ping_output(proc.stdout + proc.stderr)
    if not result.reachable and not result.error:
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        result.error = tail[-1] if tail else f"ping exited with code {proc.returncode}"
        if result.loss_pct is None:
            result.loss_pct = 100.0
    return result


def tcp_ping(host: str, port: int, count: int = 3, timeout_s: float = 2.0) -> PingResult:
    """Measure TCP handshake time — used when ICMP is unavailable and the
    service is TCP (e.g. OpenVPN over TCP)."""
    samples: list[float] = []
    last_err = None
    for _ in range(count):
        start = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout_s):
                samples.append((time.perf_counter() - start) * 1000)
        except OSError as exc:
            last_err = str(exc)
    received = len(samples)
    return PingResult(
        reachable=received > 0,
        method="tcp",
        sent=count,
        received=received,
        loss_pct=round(100 * (count - received) / count, 1),
        avg_ms=round(sum(samples) / received, 2) if samples else None,
        min_ms=round(min(samples), 2) if samples else None,
        max_ms=round(max(samples), 2) if samples else None,
        error=None if samples else last_err,
        samples=samples,
    )


@dataclass
class DnsResult:
    ok: bool
    addresses: list[str]
    duration_ms: float
    error: str | None = None


def resolve(host: str, timeout_s: float = 3.0) -> DnsResult:
    start = time.perf_counter()
    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout_s)
    try:
        infos = socket.getaddrinfo(host, None)
        addrs = sorted({i[4][0] for i in infos})
        return DnsResult(True, addrs, round((time.perf_counter() - start) * 1000, 2))
    except (socket.gaierror, OSError) as exc:
        return DnsResult(False, [], round((time.perf_counter() - start) * 1000, 2), str(exc))
    finally:
        socket.setdefaulttimeout(old)


@dataclass
class InterfaceInfo:
    exists: bool
    up: bool | None = None
    addresses: list[str] = field(default_factory=list)
    error: str | None = None


def interface_info(name: str) -> InterfaceInfo:
    """Check whether a network interface exists, is up, and which addresses it has.
    Works on Windows (adapter names like "ProtonVPN"), Linux and macOS."""
    from . import hostnet  # local import: hostnet imports this module

    iface = hostnet.find(name)
    if iface is None:
        return InterfaceInfo(False)
    return InterfaceInfo(True, up=iface.up, addresses=list(iface.addresses))


def is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False
