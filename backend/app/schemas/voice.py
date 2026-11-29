from pydantic import BaseModel
from typing import Optional


class VoiceRequest(BaseModel):
    audio_data: Optional[str] = None
    mime_type: Optional[str] = None
    text: Optional[str] = None
    language: str = "hi"


class VoiceResponse(BaseModel):
    transcript: str
    confidence: float
    language: str
