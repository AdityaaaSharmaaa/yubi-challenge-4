"""FastAPI Audit API, Prometheus /metrics endpoint, and static Dashboard server."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse

from src.engine.pipeline import evaluate_call
from src.engine.tier2_semantic import load_tier2_model
from src.observability.metrics import (
    export_prometheus_metrics,
    log_audit_result,
    record_audit_metrics,
)
from src.schemas import AuditResult, CallRecord
from src.storage import AuditStore

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(db_path: Path | str | None = None) -> FastAPI:
    """Create and configure the SentinelVoice FastAPI application."""
    resolved_db = db_path or os.getenv("SENTINEL_DB_PATH", "data/sentinel_audit.db")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        load_tier2_model()
        store = AuditStore(resolved_db)
        app.state.store = store
        try:
            yield
        finally:
            store.close()

    app = FastAPI(
        title="SentinelVoice Audit API",
        version="0.1.0",
        description="Deterministic-first Safety & Invariant Verification Engine",
        lifespan=lifespan,
    )

    def _get_store(request: Request) -> AuditStore:
        store: AuditStore | None = getattr(request.app.state, "store", None)
        if store is None:
            store = AuditStore(resolved_db)
            request.app.state.store = store
        return store

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "offline": True}

    @app.post("/api/audit", response_model=AuditResult)
    @app.post("/audit", response_model=AuditResult, include_in_schema=False)
    async def audit_call(record: CallRecord, request: Request) -> AuditResult:
        result = evaluate_call(record)
        store = _get_store(request)
        store.save_result(result)
        record_audit_metrics(result)
        log_audit_result(result)
        return result

    @app.post("/api/stream")
    @app.post("/stream", include_in_schema=False)
    async def audit_stream(records: list[CallRecord], request: Request) -> dict[str, Any]:
        results = [evaluate_call(rec) for rec in records]
        store = _get_store(request)
        store.save_batch(results)
        for res in results:
            record_audit_metrics(res)
            log_audit_result(res)
        return {
            "total": len(results),
            "results": [res.model_dump(mode="json") for res in results],
        }

    @app.get("/api/stats")
    async def get_stats(request: Request, limit: int = 25) -> dict[str, Any]:
        store = _get_store(request)
        stats = store.get_stats()
        recent = store.get_recent_audits(limit=limit)
        return {
            **stats,
            "recent_audits": [res.model_dump(mode="json") for res in recent],
        }

    @app.get("/api/audits/{call_id}", response_model=AuditResult)
    async def get_audit(call_id: str, request: Request) -> AuditResult:
        store = _get_store(request)
        result = store.get_audit_by_id(call_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"Audit '{call_id}' not found")
        return result

    @app.get("/metrics")
    async def prometheus_metrics() -> Response:
        payload, content_type = export_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    return app


app = create_app()
