"""Finds VPN adapters on this host and starts monitoring them automatically."""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import delete, select

from ..config import settings
from ..database import SessionLocal
from ..models import DismissedInterface, VpnClient
from ..monitoring import hostnet

log = logging.getLogger("vpndoctor.discovery")


def purge_simulated() -> int:
    """Remove simulated clients (and their history) when simulation is disabled."""
    if settings.enable_simulation:
        return 0
    with SessionLocal() as db:
        ids = list(db.scalars(select(VpnClient.id).where(VpnClient.mode == "simulated")))
        for cid in ids:
            db.delete(db.get(VpnClient, cid))
        db.commit()
    if ids:
        log.info("removed_simulated_clients", extra={"count": len(ids)})
    return len(ids)


def sync_discovered() -> list[str]:
    """Create a real client for every VPN adapter not already monitored. Returns new client ids."""
    if not settings.auto_discover:
        return []
    found = [i for i in hostnet.list_interfaces() if i.kind == "vpn"]
    if not found:
        return []
    new_ids = []
    with SessionLocal() as db:
        monitored = set(db.scalars(select(VpnClient.interface)))
        dismissed = set(db.scalars(select(DismissedInterface.name)))
        names = set(db.scalars(select(VpnClient.name)))
        for iface in found:
            if iface.name in monitored or iface.name in dismissed:
                continue
            name = f"{iface.vpn_brand or 'VPN'} — {iface.name}"
            n = 2
            while name in names:
                name, n = f"{iface.vpn_brand or 'VPN'} — {iface.name} ({n})", n + 1
            c = VpnClient(name=name, vpn_type=iface.vpn_type or "other", mode="real",
                          interface=iface.name, auto_discovered=True, dns_test_host="example.com")
            db.add(c)
            db.flush()
            names.add(name)
            new_ids.append(c.id)
            log.info("vpn_adapter_discovered", extra={"interface": iface.name, "brand": iface.vpn_brand,
                                                      "description": iface.description})
        db.commit()
    return new_ids


def dismiss(interface: str) -> None:
    with SessionLocal() as db:
        if not db.get(DismissedInterface, interface):
            db.add(DismissedInterface(name=interface))
            db.commit()


def undismiss(interface: str) -> None:
    with SessionLocal() as db:
        db.execute(delete(DismissedInterface).where(DismissedInterface.name == interface))
        db.commit()


async def sync_async() -> list[str]:
    return await asyncio.to_thread(sync_discovered)
