from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .monitoring.simulator import SCENARIOS

# Values below are passed as arguments to ping/wg; never allow a leading "-".
_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})(?:\.[A-Za-z0-9-]{1,63})*\.?$")
# Windows adapter names can contain spaces, e.g. "Ethernet 2" or "Local Area Connection* 3".
_IFACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.()*#-]{0,63}$")


def _host(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    v = v.strip()
    try:
        ipaddress.ip_address(v)
        return v
    except ValueError:
        pass
    if not _HOST_RE.match(v):
        raise ValueError("must be a valid hostname or IP address")
    return v


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


VpnType = Literal["wireguard", "openvpn", "other"]
Mode = Literal["real", "simulated"]


class ClientBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    vpn_type: VpnType
    mode: Mode = "real"
    interface: str
    config_path: str | None = None
    endpoint_host: str | None = None
    endpoint_port: int | None = Field(default=None, ge=1, le=65535)
    tunnel_peer_ip: str | None = None
    dns_test_host: str = "example.com"
    sim_scenario: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be blank")
        return v

    @field_validator("interface")
    @classmethod
    def _iface(cls, v: str) -> str:
        if not _IFACE_RE.match(v):
            raise ValueError("interface must be 1-64 chars: letters, digits, spaces and _ . ( ) * # -")
        return v.strip()

    @field_validator("endpoint_host", "dns_test_host")
    @classmethod
    def _hosts(cls, v):
        return _host(v)

    @field_validator("tunnel_peer_ip")
    @classmethod
    def _peer(cls, v):
        if not v:
            return None
        try:
            return str(ipaddress.ip_address(v.strip()))
        except ValueError as exc:
            raise ValueError("must be an IP address") from exc

    @field_validator("config_path")
    @classmethod
    def _cfg(cls, v):
        return v.strip() or None if v else None

    @model_validator(mode="after")
    def _scenario(self):
        if self.mode == "simulated":
            from .config import settings
            if not settings.enable_simulation:
                raise ValueError("simulation mode is disabled; only real tunnels can be monitored")
            self.sim_scenario = self.sim_scenario or "healthy"
            if self.sim_scenario not in SCENARIOS:
                raise ValueError(f"sim_scenario must be one of {sorted(SCENARIOS)}")
        else:
            self.sim_scenario = None
        if not self.dns_test_host:
            self.dns_test_host = "example.com"
        return self


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    """Partial update; validated by merging into ClientBase in the route."""
    name: str | None = None
    vpn_type: VpnType | None = None
    mode: Mode | None = None
    interface: str | None = None
    config_path: str | None = None
    endpoint_host: str | None = None
    endpoint_port: int | None = None
    tunnel_peer_ip: str | None = None
    dns_test_host: str | None = None
    sim_scenario: str | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    auto_discovered: bool = False
    status: str
    health: str
    local_address: str | None
    connected_since: datetime | None
    last_checked_at: datetime | None
    last_latency_ms: float | None
    last_packet_loss: float | None
    issue_count: int
    created_at: datetime
    uptime_seconds: int | None = None
    # Latency (ms) from the most recent runs, oldest first; None = no reply / not measured.
    latency_trend: list[float | None] = []

    @field_validator("connected_since", "last_checked_at", "created_at", mode="after")
    @classmethod
    def _tz(cls, v):
        return _utc(v)

    @model_validator(mode="after")
    def _uptime(self):
        if self.status == "connected" and self.connected_since:
            self.uptime_seconds = int((datetime.now(timezone.utc) - self.connected_since).total_seconds())
        return self


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: str
    client_name: str | None = None
    timestamp: datetime
    event_type: str
    message: str
    error: str | None
    simulated: bool

    @field_validator("timestamp", mode="after")
    @classmethod
    def _tz(cls, v):
        return _utc(v)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: str
    started_at: datetime
    duration_ms: float
    trigger: str
    simulated: bool
    overall: str
    results: list[dict]
    findings: list[dict]

    @field_validator("started_at", mode="after")
    @classmethod
    def _tz(cls, v):
        return _utc(v)


class Summary(BaseModel):
    total: int
    connected: int
    disconnected: int
    with_issues: int
    unknown: int
    simulated: int
    avg_latency_ms: float | None
    events_24h: int
    unexpected_disconnects_24h: int
    last_sweep_at: datetime | None


class SystemInfo(BaseModel):
    platform: str
    tools: dict[str, bool]
    check_interval_s: int
    tunnel_control_enabled: bool
    latency_warn_ms: float
    scenarios: dict[str, str]
    simulation_enabled: bool
    latency_fallback_target: str
    traffic_interval_s: float
