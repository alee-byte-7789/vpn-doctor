from __future__ import annotations

import asyncio
import platform
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import ConnectionEvent, HealthCheckRun, VpnClient, utcnow
from ..monitoring import hostnet
from ..monitoring.probes import tool_available
from ..monitoring.simulator import SCENARIOS
from ..schemas import (ClientBase, ClientCreate, ClientOut, ClientUpdate, EventOut, RunOut,
                       Summary, SystemInfo)
from ..services import bus, discovery, monitor, traffic

router = APIRouter(prefix="/api")


def _get_client(db: Session, client_id: str) -> VpnClient:
    c = db.get(VpnClient, client_id)
    if not c:
        raise HTTPException(404, "Client not found")
    return c


@router.get("/health")
def app_health():
    return {"status": "ok"}


@router.get("/system", response_model=SystemInfo)
def system_info():
    return SystemInfo(
        platform=f"{platform.system()} {platform.release()}",
        tools={t: tool_available(t) for t in ("wg", "wg-quick", "openvpn", "ping", "ip")},
        check_interval_s=settings.check_interval,
        tunnel_control_enabled=settings.allow_tunnel_control,
        latency_warn_ms=settings.latency_warn_ms,
        scenarios=SCENARIOS if settings.enable_simulation else {},
        simulation_enabled=settings.enable_simulation,
        latency_fallback_target=settings.latency_fallback_target,
        traffic_interval_s=settings.traffic_interval,
    )


@router.get("/interfaces")
async def interfaces():
    """Every network adapter on the backend host, with live throughput."""
    items = await asyncio.to_thread(hostnet.list_interfaces)
    rates = traffic.snapshot()
    order = {"vpn": 0, "wifi": 1, "ethernet": 2, "other": 3, "virtual": 4, "loopback": 5}
    out = [{**i.to_dict(), **rates.get(i.name, {})} for i in items]
    out.sort(key=lambda x: (order.get(x["kind"], 9), not x["up"], x["name"].lower()))
    return out


@router.post("/discover")
async def discover():
    await asyncio.to_thread(hostnet.list_interfaces, 0)
    new = await discovery.sync_async()
    for cid in new:
        await monitor.run_client_check(cid, "manual")
    bus.publish("update", {"discovered": new})
    return {"added": len(new)}


@router.get("/stream")
async def stream(request: Request):
    """Server-Sent Events: `traffic` every few seconds, `update` whenever data changes."""
    q = bus.subscribe()

    async def gen():
        try:
            yield "retry: 3000\nevent: hello\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/summary", response_model=Summary)
def summary(db: Session = Depends(get_db)):
    clients = list(db.scalars(select(VpnClient)))
    since = utcnow() - timedelta(hours=24)
    lat = [c.last_latency_ms for c in clients if c.status == "connected" and c.last_latency_ms is not None]
    events_24h = db.scalar(select(func.count()).select_from(ConnectionEvent)
                           .where(ConnectionEvent.timestamp >= since)) or 0
    drops = db.scalar(select(func.count()).select_from(ConnectionEvent).where(
        ConnectionEvent.timestamp >= since, ConnectionEvent.event_type == "unexpected_disconnect")) or 0
    last = db.scalar(select(func.max(HealthCheckRun.started_at)))
    return Summary(
        total=len(clients),
        connected=sum(c.status == "connected" for c in clients),
        disconnected=sum(c.status == "disconnected" for c in clients),
        unknown=sum(c.status == "unknown" for c in clients),
        with_issues=sum(c.issue_count > 0 for c in clients),
        simulated=sum(c.mode == "simulated" for c in clients),
        avg_latency_ms=round(sum(lat) / len(lat), 1) if lat else None,
        events_24h=events_24h,
        unexpected_disconnects_24h=drops,
        last_sweep_at=monitor.as_utc(last),
    )


# ------------------------------------------------------------------ clients

TREND_POINTS = 24


def _latency_trend(db: Session, client_id: str) -> list[float | None]:
    runs = db.scalars(select(HealthCheckRun).where(HealthCheckRun.client_id == client_id)
                      .order_by(HealthCheckRun.id.desc()).limit(TREND_POINTS))
    trend = []
    for run in runs:
        lat = next((r for r in run.results if r["key"] == "latency"), None)
        trend.append(lat["value"] if lat and lat["status"] != "skip" else None)
    return trend[::-1]


@router.get("/clients", response_model=list[ClientOut])
def list_clients(db: Session = Depends(get_db)):
    out = []
    for c in db.scalars(select(VpnClient).order_by(VpnClient.created_at)):
        item = ClientOut.model_validate(c)
        item.latency_trend = _latency_trend(db, c.id)
        out.append(item)
    return out


@router.post("/clients", response_model=ClientOut, status_code=201)
async def create_client(body: ClientCreate, db: Session = Depends(get_db)):
    c = VpnClient(**body.model_dump())
    discovery.undismiss(c.interface)
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A client named '{body.name}' already exists")
    await monitor.run_client_check(c.id, "manual")
    db.refresh(c)
    return c


@router.get("/clients/{client_id}", response_model=ClientOut)
def get_client(client_id: str, db: Session = Depends(get_db)):
    return _get_client(db, client_id)


@router.patch("/clients/{client_id}", response_model=ClientOut)
async def update_client(client_id: str, body: ClientUpdate, db: Session = Depends(get_db)):
    c = _get_client(db, client_id)
    current = {k: getattr(c, k) for k in ClientBase.model_fields}
    merged = {**current, **body.model_dump(exclude_unset=True)}
    try:
        valid = ClientBase(**merged)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False))
    mode_changed = valid.mode != c.mode
    for k, v in valid.model_dump().items():
        setattr(c, k, v)
    if mode_changed:  # don't carry simulated state into real mode (or vice versa)
        c.status, c.health, c.connected_since = "unknown", "unknown", None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A client named '{valid.name}' already exists")
    await monitor.run_client_check(c.id, "manual")
    db.refresh(c)
    return c


@router.delete("/clients/{client_id}", status_code=204)
def delete_client(client_id: str, db: Session = Depends(get_db)):
    c = _get_client(db, client_id)
    if c.auto_discovered:
        discovery.dismiss(c.interface)  # don't re-add it on the next scan
    db.delete(c)
    db.commit()
    bus.publish("update", {"deleted": client_id})


# ------------------------------------------------------------------- checks

@router.post("/clients/{client_id}/check", response_model=RunOut)
async def check_client(client_id: str, db: Session = Depends(get_db)):
    _get_client(db, client_id)
    run = await monitor.run_client_check(client_id, "manual")
    if run is None:
        raise HTTPException(404, "Client not found")
    return run


@router.post("/checks/run")
async def check_all():
    n = await monitor.run_all("manual")
    return {"checked": n}


@router.get("/clients/{client_id}/runs/latest", response_model=RunOut)
def latest_run(client_id: str, db: Session = Depends(get_db)):
    _get_client(db, client_id)
    run = db.scalars(select(HealthCheckRun).where(HealthCheckRun.client_id == client_id)
                     .order_by(HealthCheckRun.id.desc()).limit(1)).first()
    if not run:
        raise HTTPException(404, "No health checks have run for this client yet")
    return run


@router.get("/clients/{client_id}/runs", response_model=list[RunOut])
def list_runs(client_id: str, limit: int = Query(20, ge=1, le=200), db: Session = Depends(get_db)):
    _get_client(db, client_id)
    return list(db.scalars(select(HealthCheckRun).where(HealthCheckRun.client_id == client_id)
                           .order_by(HealthCheckRun.id.desc()).limit(limit)))


# ------------------------------------------------------------------ actions

@router.post("/clients/{client_id}/connect", response_model=ClientOut)
async def connect(client_id: str, db: Session = Depends(get_db)):
    try:
        await monitor.connect(client_id)
    except monitor.ActionError as exc:
        raise HTTPException(exc.status_code, exc.detail)
    db.expire_all()
    return _get_client(db, client_id)


@router.post("/clients/{client_id}/disconnect", response_model=ClientOut)
async def disconnect(client_id: str, db: Session = Depends(get_db)):
    try:
        await monitor.disconnect(client_id)
    except monitor.ActionError as exc:
        raise HTTPException(exc.status_code, exc.detail)
    db.expire_all()
    return _get_client(db, client_id)


# ------------------------------------------------------------------ history

@router.get("/events", response_model=list[EventOut])
def list_events(
    client_id: str | None = None,
    event_type: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = select(ConnectionEvent, VpnClient.name).join(VpnClient).order_by(ConnectionEvent.id.desc()).limit(limit)
    if client_id:
        q = q.where(ConnectionEvent.client_id == client_id)
    if event_type:
        q = q.where(ConnectionEvent.event_type == event_type)
    out = []
    for ev, name in db.execute(q):
        item = EventOut.model_validate(ev)
        item.client_name = name
        out.append(item)
    return out
