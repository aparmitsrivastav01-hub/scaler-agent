from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.core.config import secret_is_configured, settings
from app.core.database import init_db
from app.api.v1.router import api_router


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
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(api_router, prefix="/api/v1")


@app.get("/health/diagnostics")
async def configuration_diagnostics():
    """Report safe local configuration and client initialization status only."""
    from app.services.gemini_agent import GeminiAgent
    from app.services.speech_service import SpeechService

    gemini_configured = secret_is_configured(settings.GEMINI_API_KEY)
    elevenlabs_configured = secret_is_configured(settings.ELEVENLABS_API_KEY)
    gemini_agent = GeminiAgent()
    speech_service = SpeechService()
    return {
        "gemini": {
            "configured": "configured" if gemini_configured else "not configured",
            "initialized": "initialized" if gemini_agent.enabled else "not initialized",
        },
        "elevenlabs": {
            "configured": "configured" if elevenlabs_configured else "not configured",
            "initialized": "initialized" if speech_service.client is not None else "not initialized",
        },
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "medsathi-api",
        "gemini_enabled": secret_is_configured(settings.GEMINI_API_KEY),
        "elevenlabs_enabled": secret_is_configured(settings.ELEVENLABS_API_KEY),
        "meko_enabled": settings.MEKO_ENABLED
    }
