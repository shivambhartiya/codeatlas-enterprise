from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.watsonx import get_ai_status, watsonx_generate
from modules.architecture.router import router as arch_router
from modules.assistant.router import router as assistant_router
from modules.documentation.router import router as docs_router
from modules.impact.router import router as impact_router
from modules.ingestion.router import router as ingestion_router
from modules.metrics.router import router as metrics_router
from utils.jobs import list_public_jobs

app = FastAPI(
    title="CodeAtlas Enterprise API",
    description="IBM Bob-Powered Engineering Intelligence Platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingestion_router, prefix="/api/repo", tags=["Repository Ingestion"])
app.include_router(arch_router, prefix="/api/architecture", tags=["Architecture Intelligence"])
app.include_router(assistant_router, prefix="/api/assistant", tags=["Engineering Assistant"])
app.include_router(impact_router, prefix="/api/impact", tags=["Change Impact Analysis"])
app.include_router(docs_router, prefix="/api/docs", tags=["Documentation Generation"])
app.include_router(metrics_router, prefix="/api/metrics", tags=["Engineering Metrics"])


@app.get("/health")
def health():
    return {"status": "operational", "engine": "IBM Bob"}


@app.get("/api/ai/status")
def ai_status():
    return get_ai_status()


@app.get("/api/ai/ping")
async def ai_ping():
    started = perf_counter()
    try:
        response = await watsonx_generate(
            "Reply with exactly: OK\n###END###",
            max_tokens=20,
            working_dir=str(Path(__file__).resolve().parents[1]),
        )
        return {
            "status": "ok",
            "provider": get_ai_status()["active_provider"],
            "elapsed_seconds": round(perf_counter() - started, 2),
            "response": response.strip(),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "failed",
                "provider": get_ai_status()["active_provider"],
                "elapsed_seconds": round(perf_counter() - started, 2),
                "error": str(exc),
            },
        ) from exc


@app.get("/api/jobs")
def jobs(repo_id: str | None = None):
    return {"jobs": list_public_jobs(repo_id)}


# ── Serve built frontend in production (Docker / HF Spaces) ──────────
_static_dir = Path(__file__).resolve().parent / "static"
if _static_dir.is_dir():
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve frontend SPA — try static file first, fall back to index.html."""
        file_path = _static_dir / full_path
        if full_path and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(_static_dir / "index.html")

