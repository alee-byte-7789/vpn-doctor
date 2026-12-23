"""Application settings, read from environment variables (prefix VPNDOCTOR_)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "VPNDOCTOR_DATABASE_URL", f"sqlite:///{BASE_DIR / 'vpndoctor.db'}"
    )
    # Seconds between automatic health-check sweeps (0 disables the scheduler).
    check_interval: int = int(os.getenv("VPNDOCTOR_CHECK_INTERVAL", "15"))
    # Seconds between live throughput samples pushed to the dashboard.
    traffic_interval: float = float(os.getenv("VPNDOCTOR_TRAFFIC_INTERVAL", "2"))
    # Automatically start monitoring VPN adapters found on this host.
    auto_discover: bool = _bool("VPNDOCTOR_AUTO_DISCOVER", True)
    # Simulation mode is off: only real measurements are shown. Set to 1 only
    # for offline demos; simulated clients are removed at startup when off.
    enable_simulation: bool = _bool("VPNDOCTOR_ENABLE_SIMULATION", False)
    # Latency target when a client has no in-tunnel peer IP configured.
    latency_fallback_target: str = os.getenv("VPNDOCTOR_LATENCY_TARGET", "1.1.1.1")
    # Allow the API to run `wg-quick up/down` for real WireGuard clients (needs root).
    allow_tunnel_control: bool = _bool("VPNDOCTOR_ALLOW_TUNNEL_CONTROL", False)
    log_dir: Path = Path(os.getenv("VPNDOCTOR_LOG_DIR", str(BASE_DIR / "logs")))
    log_level: str = os.getenv("VPNDOCTOR_LOG_LEVEL", "INFO")
    cors_origins: list[str] = field(
        default_factory=lambda: os.getenv(
            "VPNDOCTOR_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
    )
    # Latency (ms) above which a tunnel is flagged as degraded.
    latency_warn_ms: float = float(os.getenv("VPNDOCTOR_LATENCY_WARN_MS", "150"))
    # Packet loss (%) above which a tunnel is flagged as degraded.
    loss_warn_pct: float = float(os.getenv("VPNDOCTOR_LOSS_WARN_PCT", "5"))
    # A WireGuard handshake older than this (seconds) means the tunnel is stale.
    wg_handshake_timeout: int = int(os.getenv("VPNDOCTOR_WG_HANDSHAKE_TIMEOUT", "180"))


settings = Settings()
