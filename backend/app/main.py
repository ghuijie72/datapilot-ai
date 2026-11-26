from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes.analytics import router as analytics_router
from backend.app.api.routes.datasets import router as datasets_router
from backend.app.api.routes.monitor import router as monitor_router
from backend.app.core.config import PROJECT_ROOT, settings

app = FastAPI(
    title="DataPilot AI",
    description="面向数据分析的轻量 MVP API",
    version="0.2.0",
)

app.include_router(datasets_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(monitor_router, prefix="/api/monitor")


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "model_configured": bool(settings.openai_api_key),
        "model": settings.openai_model,
    }


app.mount("/", StaticFiles(directory=PROJECT_ROOT / "static", html=True), name="static")
