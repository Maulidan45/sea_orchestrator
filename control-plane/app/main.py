"""FastAPI app: CORS dari env, mount routers, startup create_all.

Rate limiting: middleware in-memory, max 120 request/menit per IP
(HTTP 429 bila lewat). Per-proses; restart mereset hitungan.
"""

import os
import time
from collections import defaultdict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import Base, engine
from app.logging_config import setup_logging
from app.routers import auth as auth_router
from app.routers import chat as chat_router
from app.routers import images as images_router
from app.routers import logs as logs_router
from app.routers import models as models_router
from app.routers import stats as stats_router
from app.routers import tasks as tasks_router
from app.routers import workers as workers_router

setup_logging()

RATE_LIMIT_PER_MINUTE = 120
_rate_buckets: dict[str, list[float]] = defaultdict(list)

app = FastAPI(title="MUSE AI Orchestrator — Control Plane", version="0.1.0")


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = _rate_buckets[client_ip]
    bucket[:] = [t for t in bucket if now - t < 60]
    if len(bucket) >= RATE_LIMIT_PER_MINUTE:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded: max 120 requests per minute"},
        )
    bucket.append(now)
    return await call_next(request)


def _cors_origins() -> list[str]:
    raw = os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    )
    return [o.strip() for o in raw.split(",") if o.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(workers_router.router)
app.include_router(tasks_router.router)
app.include_router(chat_router.router)
app.include_router(images_router.router)
app.include_router(models_router.router)
app.include_router(stats_router.router)
app.include_router(logs_router.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
