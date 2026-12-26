"""IntelliPulse AI - FastAPI application entrypoint."""
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (admin, anomalies, auth, chatbot, dashboard, datasets, features,
                     machine_learning, monitoring, predictions, recommendations, reports)
from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.core.metrics import record_request
from app.services.platform_settings_service import get_setting

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("intellipulse")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENV == "production" and settings.SECRET_KEY.startswith("change-me"):
        raise RuntimeError("Set a strong SECRET_KEY before running in production")
    init_db()
    log.info("IntelliPulse AI started (env=%s, llm=%s, db=%s)", settings.ENV, settings.LLM_PROVIDER, "postgres" if settings.is_postgres else "sqlite")
    yield


app = FastAPI(title=settings.APP_NAME, version="1.0.0", description="Intelligent predictive analytics and decision-support platform.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

_hits: dict[tuple, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_and_telemetry(request: Request, call_next):
    """Sliding-window rate limiter + real latency/status telemetry + maintenance guard."""
    path = request.url.path
    if path.startswith("/api/auth/login") or path.startswith("/api/auth/register"):
        bucket, limit = "auth", settings.AUTH_RATE_LIMIT_PER_MINUTE
    elif path.startswith("/api/chat"):
        bucket, limit = "chat", settings.CHAT_RATE_LIMIT_PER_MINUTE
    else:
        bucket, limit = "api", settings.RATE_LIMIT_PER_MINUTE
    key = (request.client.host if request.client else "?", bucket)
    now, dq = time.time(), _hits[key]
    while dq and now - dq[0] > 60:
        dq.popleft()
    if len(dq) >= limit:
        record_request(429, 0.0, path)
        return JSONResponse({"detail": "Too many requests - slow down"}, status_code=429, headers={"Retry-After": "30"})
    dq.append(now)

    # Maintenance mode blocks non-admin analytics endpoints cleanly (never blocks health/status/auth/admin).
    if (path.startswith("/api/") and not path.startswith(("/api/health", "/api/status", "/api/auth", "/api/admin"))):
        try:
            with SessionLocal() as db:
                if bool(get_setting(db, "maintenance_mode", False)):
                    msg = str(get_setting(db, "maintenance_message", "Platform is under maintenance."))
                    record_request(503, 0.0, path)
                    return JSONResponse({"detail": msg}, status_code=503)
        except Exception:
            pass  # never break requests if settings table isn't initialized yet

    t0 = time.perf_counter()
    response = await call_next(request)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    record_request(response.status_code, latency_ms, path)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


for r in (auth, admin, dashboard, datasets, machine_learning, predictions, anomalies, chatbot,
          recommendations, reports, monitoring, features):
    app.include_router(r.router)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.APP_NAME, "llm_provider": settings.LLM_PROVIDER, "embedding_backend": settings.EMBEDDING_BACKEND}
