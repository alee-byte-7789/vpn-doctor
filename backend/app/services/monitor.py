"""Orchestrates health-check runs, state transitions, history and tunnel actions."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..diagnostics import engine
from ..models import ConnectionEvent, HealthCheckRun, VpnClient, utcnow
from ..monitoring import checks, simulator, wireguard
from . import bus, discovery

log = logging.getLogger("vpndoctor.monitor")

RUN_RETENTION = 200  # health-check runs kept per client
_locks: dict[str, asyncio.Lock] = {}


class ActionError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


def record_event(db: Session, client: VpnClient, event_type: str, message: str,
                 error: str | None = None, simulated: bool | None = None) -> ConnectionEvent:
    ev = ConnectionEvent(
        client_id=client.id, event_type=event_type, message=message, error=error,
        simulated=client.mode == "simulated" if simulated is None else simulated,
    )
    db.add(ev)
    log.info("connection_event", extra={"client": client.name, "event": event_type,
                                        "detail": message, "error": error, "simulated": ev.simulated})
    return ev


def _snapshot(db: Session, c: VpnClient) -> checks.ClientSnapshot:
    since = utcnow() - timedelta(hours=24)
    drops = db.scalar(
        select(func.count()).select_from(ConnectionEvent).where(
            ConnectionEvent.client_id == c.id,
            ConnectionEvent.event_type == "unexpected_disconnect",
            ConnectionEvent.timestamp >= since,
        )
    ) or 0
    return checks.ClientSnapshot(
        id=c.id, name=c.name, vpn_type=c.vpn_type, mode=c.mode, interface=c.interface,
        config_path=c.config_path, endpoint_host=c.endpoint_host, endpoint_port=c.endpoint_port,
        tunnel_peer_ip=c.tunnel_peer_ip, dns_test_host=c.dns_test_host, sim_scenario=c.sim_scenario,
        desired_state=c.desired_state, disconnects_24h=drops,
    )


def _apply_transition(db: Session, c: VpnClient, obs: checks.Observation) -> None:
    prev = c.status
    now_up = obs.tunnel_up
    if now_up and prev != "connected":
        record_event(db, c, "connected",
                     "Tunnel detected up" if prev == "unknown" else "Tunnel connected")
        c.connected_since = utcnow()
    elif not now_up and prev == "connected":
        if c.desired_state == "up":
            record_event(db, c, "unexpected_disconnect", "Tunnel dropped unexpectedly", obs.error)
        else:
            record_event(db, c, "disconnected", "Tunnel went down")
        c.connected_since = None
    elif not now_up and prev == "unknown" and c.desired_state == "up":
        record_event(db, c, "disconnected", "Tunnel down on first check", obs.error)
    c.status = "connected" if now_up else "disconnected"


def _prune(db: Session, client_id: str) -> None:
    cutoff = db.scalars(
        select(HealthCheckRun.id).where(HealthCheckRun.client_id == client_id)
        .order_by(HealthCheckRun.id.desc()).offset(RUN_RETENTION).limit(1)
    ).first()
    if cutoff:
        db.execute(delete(HealthCheckRun).where(
            HealthCheckRun.client_id == client_id, HealthCheckRun.id <= cutoff))


async def run_client_check(client_id: str, trigger: str = "scheduled") -> HealthCheckRun | None:
    lock = _locks.setdefault(client_id, asyncio.Lock())
    async with lock:
        with SessionLocal() as db:
            c = db.get(VpnClient, client_id)
            if not c:
                return None
            snap = _snapshot(db, c)

        started = utcnow()
        try:
            suite = await asyncio.to_thread(checks.run_checks, snap)
        except Exception:  # never let one client break the sweep
            log.exception("health_check_crashed", extra={"client": snap.name})
            raise

        findings = engine.to_dicts(engine.diagnose(suite.results, snap.vpn_type, snap.desired_state == "up"))
        overall = checks.overall_status(suite.results)
        if snap.desired_state != "up" and overall == "critical" and not any(
                f["severity"] == "critical" for f in findings):
            overall = "warning"

        with SessionLocal() as db:
            c = db.get(VpnClient, client_id)
            if not c:  # deleted while checks ran
                return None
            run = HealthCheckRun(
                client_id=c.id, started_at=started, duration_ms=round(suite.duration_ms, 1),
                trigger=trigger, simulated=suite.simulated, overall=overall,
                results=suite.results, findings=findings,
            )
            db.add(run)
            _apply_transition(db, c, suite.observation)
            c.health = overall
            c.last_checked_at = utcnow()
            c.last_latency_ms = suite.observation.latency_ms
            c.last_packet_loss = suite.observation.loss_pct
            c.local_address = suite.observation.local_address or c.local_address
            c.issue_count = sum(1 for f in findings if f["severity"] in {"critical", "warning"})
            db.flush()
            _prune(db, c.id)
            db.commit()
            db.refresh(run)
            bus.publish("update", {"client_id": c.id, "overall": overall, "status": c.status})
            log.info("health_check_complete", extra={
                "client": c.name, "overall": overall, "simulated": suite.simulated,
                "duration_ms": run.duration_ms, "issues": c.issue_count, "trigger": trigger})
            return run


async def run_all(trigger: str = "scheduled") -> int:
    with SessionLocal() as db:
        ids = list(db.scalars(select(VpnClient.id)))
    results = await asyncio.gather(*(run_client_check(i, trigger) for i in ids), return_exceptions=True)
    for r in results:
        if isinstance(r, Exception):
            log.error("health_check_failed", extra={"error": repr(r)})
    return len(ids)


# ---------------------------------------------------------------- actions

async def connect(client_id: str) -> None:
    with SessionLocal() as db:
        c = db.get(VpnClient, client_id)
        if not c:
            raise ActionError(404, "Client not found")
        if c.mode == "real":
            _check_real_control_allowed(c)
        c.desired_state = "up"
        record_event(db, c, "connect_attempt", "Connection attempt started")
        db.commit()

        if c.mode == "simulated":
            s = simulator.sample(c.sim_scenario, desired_up=True)
            ok, msg = s.connect_error is None, s.connect_error or ""
        else:
            ok, msg = await asyncio.to_thread(wireguard.quick, "up", c.config_path or c.interface)

        if ok:
            record_event(db, c, "connected", "Connection established")
            c.status, c.connected_since = "connected", utcnow()
        else:
            record_event(db, c, "connect_failed", "Connection attempt failed", msg)
            c.status = "disconnected"
        db.commit()
        bus.publish("update", {"client_id": client_id})
    await run_client_check(client_id, "manual")


async def disconnect(client_id: str) -> None:
    with SessionLocal() as db:
        c = db.get(VpnClient, client_id)
        if not c:
            raise ActionError(404, "Client not found")
        if c.mode == "real":
            _check_real_control_allowed(c)
            ok, msg = await asyncio.to_thread(wireguard.quick, "down", c.config_path or c.interface)
            if not ok:
                record_event(db, c, "disconnect_failed", "Disconnect failed", msg)
                db.commit()
                raise ActionError(502, f"wg-quick down failed: {msg}")
        c.desired_state = "down"
        record_event(db, c, "disconnected", "Disconnected by operator")
        c.status, c.connected_since = "disconnected", None
        db.commit()
        bus.publish("update", {"client_id": client_id})
    await run_client_check(client_id, "manual")


def _check_real_control_allowed(c: VpnClient) -> None:
    if c.vpn_type == "other":
        raise ActionError(400, "Connect and disconnect this tunnel from its own VPN app; VPNDOCTOR monitors it.")
    if c.vpn_type != "wireguard":
        raise ActionError(400, "Connect/disconnect is only supported for WireGuard clients; "
                               "manage OpenVPN with your service manager (systemctl start openvpn-client@<name>).")
    if not settings.allow_tunnel_control:
        raise ActionError(403, "Tunnel control is disabled. Set VPNDOCTOR_ALLOW_TUNNEL_CONTROL=1 and run the "
                               "backend with root privileges to allow wg-quick up/down.")


# -------------------------------------------------------------- scheduler

async def scheduler_loop(stop: asyncio.Event) -> None:
    interval = settings.check_interval
    log.info("scheduler_started", extra={"interval_s": interval})
    while not stop.is_set():
        try:
            new = await discovery.sync_async()
            if new:
                bus.publish("update", {"discovered": new})
            await run_all("scheduled")
        except Exception:
            log.exception("scheduler_sweep_failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
