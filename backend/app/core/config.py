from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict
from typing import List, Optional
from pathlib import Path


PROJECT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def secret_is_configured(value: Optional[str]) -> bool:
    """Treat common .env template values as missing credentials."""
    normalized = (value or "").strip().lower()
    return bool(normalized) and not (
        normalized.startswith("your_")
        or normalized.endswith("_here")
        or normalized in {"placeholder", "changeme", "change_me", "replace_me"}
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        case_sensitive=True,
        extra="ignore",
    )

    # API Configuration
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "MedSathi"
    
    # CORS
    ALLOWED_ORIGINS: List[str] = ["http://localhost:5173", "http://localhost:3000"]
    
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./medsathi.db"
    
    # AI Services
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_VOICE_ID: str = "EXAVITQu4vr4xnSDxMaL"
    
    # External Services
    GEOAPIFY_API_KEY: str = ""
    WHATSAPP_API_KEY: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    
    # Meko Context Engine
    MEKO_MCP_URL: str = "https://mcp.mekodata.ai/mcp"
    MEKO_API_KEY: str = ""
    MEKO_DATAPACK_ID: str = ""
    MEKO_ENABLED: bool = False
    
    # Frontend URL (for CORS - optional)
    FRONTEND_URL: str = "http://localhost:5173"
    
def load_settings() -> Settings:
    """Load backend settings from the project's absolute .env path.

    Passing the path explicitly keeps startup independent of the terminal's
    working directory. ``env_ignore_empty`` preserves non-empty OS overrides
    while allowing an empty inherited variable to fall back to this file.
    """
    return Settings(_env_file=PROJECT_ENV_FILE, _env_file_encoding="utf-8")


settings = load_settings()
