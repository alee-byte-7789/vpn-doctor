from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class VpnClient(Base):
    """A monitored VPN test client (one tunnel)."""

    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    vpn_type: Mapped[str] = mapped_column(String(16))  # wireguard | openvpn
    mode: Mapped[str] = mapped_column(String(16), default="real")  # real | simulated
    interface: Mapped[str] = mapped_column(String(32))  # e.g. wg0 / tun0
    config_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    endpoint_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    endpoint_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tunnel_peer_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dns_test_host: Mapped[str] = mapped_column(String(255), default="example.com")
    sim_scenario: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # True when VPNDOCTOR found this adapter itself (see services/discovery.py)
    auto_discovered: Mapped[bool] = mapped_column(Boolean, default=False)

    # Operator intent: "up" means the tunnel is expected to be connected.
    desired_state: Mapped[str] = mapped_column(String(8), default="up")

    # Latest observed state (updated by each health-check run)
    status: Mapped[str] = mapped_column(String(16), default="unknown")  # connected|disconnected|unknown
    health: Mapped[str] = mapped_column(String(16), default="unknown")  # healthy|warning|critical|unknown
    local_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    connected_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_packet_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    issue_count: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    events: Mapped[list[ConnectionEvent]] = relationship(
        back_populates="client", cascade="all, delete-orphan", passive_deletes=True
    )
    runs: Mapped[list[HealthCheckRun]] = relationship(
        back_populates="client", cascade="all, delete-orphan", passive_deletes=True
    )


class HealthCheckRun(Base):
    """One execution of the full check suite for a client."""

    __tablename__ = "health_check_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    duration_ms: Mapped[float] = mapped_column(Float, default=0)
    trigger: Mapped[str] = mapped_column(String(16), default="scheduled")  # scheduled|manual
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    overall: Mapped[str] = mapped_column(String(16))  # healthy|warning|critical
    results: Mapped[list] = mapped_column(JSON, default=list)
    findings: Mapped[list] = mapped_column(JSON, default=list)

    client: Mapped[VpnClient] = relationship(back_populates="runs")


class ConnectionEvent(Base):
    """Connection history entry."""

    __tablename__ = "connection_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # connect_attempt | connected | connect_failed | disconnected | unexpected_disconnect
    event_type: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)

    client: Mapped[VpnClient] = relationship(back_populates="events")


class DismissedInterface(Base):
    """Auto-discovered adapters the operator removed; never re-added automatically."""

    __tablename__ = "dismissed_interfaces"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    dismissed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
