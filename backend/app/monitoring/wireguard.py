"""Real WireGuard integration via the `wg` / `wg-quick` CLI tools."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field

from .probes import tool_available


@dataclass
class WgPeer:
    public_key: str
    endpoint: str | None
    allowed_ips: list[str]
    latest_handshake: int  # unix seconds, 0 = never
    rx_bytes: int
    tx_bytes: int

    @property
    def handshake_age(self) -> int | None:
        return None if self.latest_handshake == 0 else int(time.time()) - self.latest_handshake


@dataclass
class WgStatus:
    available: bool  # could we query the interface at all?
    interface_found: bool = False
    listen_port: int | None = None
    peers: list[WgPeer] = field(default_factory=list)
    error: str | None = None


def parse_dump(output: str) -> WgStatus:
    """Parse `wg show <iface> dump`. First line = interface, rest = peers."""
    lines = [l for l in output.strip().splitlines() if l.strip()]
    if not lines:
        return WgStatus(True, False, error="empty output from wg")
    iface = lines[0].split("\t")
    status = WgStatus(True, True)
    if len(iface) >= 3 and iface[2].isdigit():
        status.listen_port = int(iface[2])
    for line in lines[1:]:
        p = line.split("\t")
        if len(p) < 7:
            continue
        status.peers.append(
            WgPeer(
                public_key=p[0],
                endpoint=None if p[2] == "(none)" else p[2],
                allowed_ips=[] if p[3] == "(none)" else p[3].split(","),
                latest_handshake=int(p[4]) if p[4].isdigit() else 0,
                rx_bytes=int(p[5]) if p[5].isdigit() else 0,
                tx_bytes=int(p[6]) if p[6].isdigit() else 0,
            )
        )
    return status


def show(interface: str) -> WgStatus:
    if not tool_available("wg"):
        return WgStatus(False, error="WireGuard tools (`wg`) are not installed on this host")
    try:
        proc = subprocess.run(
            ["wg", "show", interface, "dump"], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return WgStatus(False, error=str(exc))
    if proc.returncode != 0:
        err = proc.stderr.strip()
        if any(k in err for k in ("Operation not permitted", "Permission denied", "Access is denied", "access denied")):
            return WgStatus(False, error="Permission denied running `wg show` (run the backend as Administrator / with sudo)")
        if "No such device" in err or "does not exist" in err or "not found" in err.lower():
            return WgStatus(True, False, error=f"Interface {interface} does not exist")
        return WgStatus(True, False, error=err or f"wg exited with {proc.returncode}")
    return parse_dump(proc.stdout)


def quick(action: str, target: str) -> tuple[bool, str]:
    """Run `wg-quick up|down <iface-or-config>`. Requires root."""
    if action not in {"up", "down"}:
        raise ValueError(action)
    if not tool_available("wg-quick"):
        return False, "`wg-quick` is not installed on this host"
    try:
        proc = subprocess.run(
            ["wg-quick", action, target], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    out = (proc.stderr or proc.stdout).strip()
    return proc.returncode == 0, out or f"wg-quick {action} exited with {proc.returncode}"
