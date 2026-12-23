"""Real OpenVPN integration: process + tun/tap interface detection."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

from .probes import SYSTEM, interface_info, tool_available


@dataclass
class OvpnStatus:
    binary_installed: bool
    process_running: bool | None  # None = could not determine
    interface_found: bool
    interface_up: bool | None
    addresses: list[str]
    error: str | None = None


def _process_running() -> bool | None:
    if SYSTEM == "Linux" and os.path.isdir("/proc"):
        try:
            for pid in os.listdir("/proc"):
                if not pid.isdigit():
                    continue
                try:
                    with open(f"/proc/{pid}/comm") as f:
                        if f.read().strip() == "openvpn":
                            return True
                except OSError:
                    continue
            return False
        except OSError:
            return None
    cmd = ["tasklist"] if SYSTEM == "Windows" else ["pgrep", "-x", "openvpn"]
    if not tool_available(cmd[0]):
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if SYSTEM == "Windows":
        return "openvpn.exe" in out.stdout.lower()
    return out.returncode == 0


def status(interface: str) -> OvpnStatus:
    iface = interface_info(interface)
    return OvpnStatus(
        binary_installed=tool_available("openvpn"),
        process_running=_process_running(),
        interface_found=iface.exists,
        interface_up=iface.up,
        addresses=iface.addresses,
        error=iface.error,
    )
