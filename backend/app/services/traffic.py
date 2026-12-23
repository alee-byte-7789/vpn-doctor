"""Live throughput: samples real interface byte counters and pushes rates
(bytes/second) to the dashboard every `traffic_interval` seconds."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

from ..config import settings
from ..monitoring import hostnet
from . import bus

log = logging.getLogger("vpndoctor.traffic")

HISTORY = 60  # samples kept per interface (2 minutes at 2s)

_last: dict[str, tuple[float, int, int]] = {}
history: dict[str, deque[tuple[float, float, float]]] = {}  # name -> (ts, rx_bps, tx_bps)


def _sample() -> dict[str, dict]:
    now = time.time()
    counters = hostnet.read_counters()
    rates: dict[str, dict] = {}
    for name, (rx, tx) in counters.items():
        prev = _last.get(name)
        _last[name] = (now, rx, tx)
        if not prev:
            continue
        dt = now - prev[0]
        if dt <= 0:
            continue
        # counters can reset when an adapter reconnects
        rx_bps = max(0.0, (rx - prev[1]) / dt)
        tx_bps = max(0.0, (tx - prev[2]) / dt)
        h = history.setdefault(name, deque(maxlen=HISTORY))
        h.append((now, round(rx_bps, 1), round(tx_bps, 1)))
        rates[name] = {"rx_bps": round(rx_bps, 1), "tx_bps": round(tx_bps, 1), "rx_total": rx, "tx_total": tx}
    return rates


def snapshot() -> dict[str, dict]:
    """Current rate plus recent history for every interface (used on page load)."""
    out = {}
    for name, h in history.items():
        if not h:
            continue
        ts, rx, tx = h[-1]
        out[name] = {"rx_bps": rx, "tx_bps": tx, "rx_hist": [x[1] for x in h], "tx_hist": [x[2] for x in h]}
    return out


async def sampler_loop(stop: asyncio.Event) -> None:
    interval = max(1.0, settings.traffic_interval)
    log.info("traffic_sampler_started", extra={"interval_s": interval})
    while not stop.is_set():
        try:
            rates = await asyncio.to_thread(_sample)
            if rates:
                bus.publish("traffic", {"ts": time.time(), "rates": rates})
        except Exception as exc:
            log.warning("traffic_sample_failed", extra={"error": str(exc)})
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
