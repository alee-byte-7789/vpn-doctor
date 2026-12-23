from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routes import router
from .config import settings
from .database import init_db
from .logging_config import setup_logging
from .services import discovery, monitor, traffic

setup_logging()
log = logging.getLogger("vpndoctor")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    discovery.purge_simulated()
    await discovery.sync_async()
    stop = asyncio.Event()
    tasks = []
    if settings.check_interval > 0:
        tasks.append(asyncio.create_task(monitor.scheduler_loop(stop)))
    if settings.traffic_interval > 0:
        tasks.append(asyncio.create_task(traffic.sampler_loop(stop)))
    log.info("startup_complete", extra={"db": settings.database_url})
    yield
    stop.set()
    for t in tasks:
        await t


app = FastAPI(title="VPNDOCTOR API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"]
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled_error", extra={"path": request.url.path})
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
    log.info("request", extra={"method": request.method, "path": request.url.path,
                               "status": response.status_code,
                               "ms": round((time.perf_counter() - start) * 1000, 1)})
    return response


app.include_router(router)
