from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict
from typing import List, Optional
from pathlib import Path
import json


PROJECT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = BACKEND_ROOT / "medsathi.db"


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
    CORS_ORIGINS: str = ""
    
    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
    CATALOGUE_EXPECTED_RECORDS: int = 508
    
    # AI Services
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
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
    TINYFISH_ENABLED: bool = False
    
    # Frontend URL (for CORS - optional)
    FRONTEND_URL: str = "http://localhost:5173"

    def resolved_cors_origins(self) -> List[str]:
        """Resolve explicit comma-separated or JSON CORS origins safely."""
        raw = self.CORS_ORIGINS.strip()
        if not raw:
            origins = self.ALLOWED_ORIGINS
        elif raw.startswith("["):
            decoded = json.loads(raw)
            if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
                raise ValueError("CORS_ORIGINS must be a list of origin strings")
            origins = decoded
        else:
            origins = [origin.strip() for origin in raw.split(",") if origin.strip()]

        normalized = list(dict.fromkeys(origin.rstrip("/") for origin in origins if origin.strip()))
        if not normalized or "*" in normalized:
            raise ValueError("CORS_ORIGINS must contain explicit origins and cannot use '*'")
        return normalized
    
def load_settings() -> Settings:
    """Load backend settings from the project's absolute .env path.

    Passing the path explicitly keeps startup independent of the terminal's
    working directory. ``env_ignore_empty`` preserves non-empty OS overrides
    while allowing an empty inherited variable to fall back to this file.
    """
    return Settings(_env_file=PROJECT_ENV_FILE, _env_file_encoding="utf-8")


settings = load_settings()
