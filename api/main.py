"""
api.main
~~~~~~~~
Main FastAPI application entry point for the SQAM Requirements Quality Analyzer.
Provides REST API endpoints wrapped around the 5-layer pipeline and SRS evolution engine.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure sqam_analyzer package is available in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
if str(ANALYZER_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZER_DIR))

from dotenv import load_dotenv
load_dotenv(Path("E:/sem 7/SQAM_Project_Code/.env"))
load_dotenv(ROOT_DIR / ".env")

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.analyze import router as analyze_router
from api.routes.batch import router as batch_router
from api.routes.documents import router as documents_router
from api.routes.evolution import router as evolution_router
from api.routes.evaluation import router as evaluation_router
from api.routes.settings import router as settings_router
from api.routes.export import router as export_router
from api.db.engine import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sqam_api")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        init_db()
    except Exception as exc:
        logger.warning("Deferred database initialization (%s)", exc)
    yield


app = FastAPI(
    title="SQAM Requirement Quality Analyzer API",
    description="REST API wrapping ISO/IEC/IEEE 29148 5-layer LLM requirement analysis and SRS evolution pipeline.",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for React frontend (Vite dev server default: http://localhost:5173, preview: http://localhost:4173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount feature routers
app.include_router(analyze_router)
app.include_router(batch_router)
app.include_router(documents_router)
app.include_router(evolution_router)
app.include_router(evaluation_router)
app.include_router(settings_router)
app.include_router(export_router)


@app.get("/api/health")
def health_check():
    """Service health and readiness check."""
    return {
        "status": "healthy",
        "service": "sqam-analyzer-api",
        "version": "1.0.0",
    }
