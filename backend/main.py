from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import secret_is_configured, settings
from app.core.database import get_db, init_db
from app.api.v1.router import api_router
from app.models.medicine import Medicine
from app.services.gemini_agent import get_gemini_runtime_status


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    # Initialize database tables
    await init_db()
    yield
    # Shutdown


app = FastAPI(
    title="MedSathi API",
    description="Voice-first AI healthcare agent for India",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.resolved_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(api_router, prefix="/api/v1")


@app.get("/health/diagnostics")
async def configuration_diagnostics():
    """Report safe local configuration and client initialization status only."""
    from app.services.gemini_agent import GeminiAgent, get_gemini_runtime_status
    from app.services.speech_service import SpeechService
    from app.services.pharmacy_service import PharmacyService

    gemini_configured = secret_is_configured(settings.GEMINI_API_KEY)
    elevenlabs_configured = secret_is_configured(settings.ELEVENLABS_API_KEY)
    gemini_agent = GeminiAgent()
    speech_service = SpeechService()
    return {
        "gemini": {
            "configured": "configured" if gemini_configured else "not configured",
            "initialized": "initialized" if gemini_agent.enabled else "not initialized",
            "runtime_status": get_gemini_runtime_status(),
        },
        "elevenlabs": {
            "configured": "configured" if elevenlabs_configured else "not configured",
            "initialized": "initialized" if speech_service.client is not None else "not initialized",
        },
        "geoapify": {
            "configured": "configured" if PharmacyService().enabled else "not configured",
            "initialized": "initialized" if PharmacyService().enabled else "not initialized",
        },
        "meko": {"enabled": bool(settings.MEKO_ENABLED and settings.MEKO_API_KEY)},
        "tinyfish": {"enabled": bool(settings.TINYFISH_ENABLED)},
    }


@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    catalogue_count = await db.scalar(select(func.count()).select_from(Medicine))
    if catalogue_count != settings.CATALOGUE_EXPECTED_RECORDS:
        raise HTTPException(status_code=503, detail="Medicine catalogue is not ready")
    return {
        "status": "healthy",
        "service": "medsathi-api",
        "catalogue_records": catalogue_count,
        "gemini_enabled": secret_is_configured(settings.GEMINI_API_KEY),
        "gemini_runtime_status": get_gemini_runtime_status(),
        "elevenlabs_enabled": secret_is_configured(settings.ELEVENLABS_API_KEY),
        "meko_enabled": bool(settings.MEKO_ENABLED and settings.MEKO_API_KEY),
        "tinyfish_enabled": bool(settings.TINYFISH_ENABLED),
    }
