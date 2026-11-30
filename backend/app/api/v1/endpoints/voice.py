import base64
import binascii
from fastapi import APIRouter, HTTPException
from app.schemas.voice import VoiceRequest, VoiceResponse
from app.services.speech_service import SpeechProviderError, SpeechService
from app.services.gemini_agent import set_gemini_runtime_status
from app.core.config import secret_is_configured, settings

router = APIRouter()


@router.post("/transcribe", response_model=VoiceResponse)
async def transcribe_audio(request: VoiceRequest):
    """Transcribe browser-recorded audio with the configured Gemini service."""
    if request.text:
        return VoiceResponse(
            transcript=request.text,
            confidence=0.95,
            language=request.language
        )
    
    if request.audio_data:
        speech_service = SpeechService()
        if not secret_is_configured(settings.GEMINI_API_KEY):
            raise HTTPException(status_code=503, detail="Gemini API key is not configured for speech recognition")
        try:
            audio_bytes = base64.b64decode(request.audio_data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="audio_data must be valid base64")
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Audio recording is empty")
        if len(audio_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Audio recording exceeds the 15 MB limit")
        try:
            transcript = await speech_service.speech_to_text(
                audio_bytes,
                mime_type=request.mime_type or "audio/webm",
                language=request.language,
            )
        except SpeechProviderError as exc:
            if exc.status_code == 429:
                set_gemini_runtime_status("degraded")
                raise HTTPException(
                    status_code=429,
                    detail="Speech recognition is temporarily at its Gemini usage limit. Please try again later.",
                ) from exc
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Speech transcription failed ({type(exc).__name__})") from exc
        if not transcript:
            raise HTTPException(status_code=422, detail="No speech detected in the recording")
        return VoiceResponse(transcript=transcript, confidence=0.0, language=request.language)
    
    raise HTTPException(status_code=400, detail="Either text or audio_data must be provided")


@router.post("/synthesize", response_model=dict)
async def synthesize_speech(request: VoiceRequest):
    """
    Convert text to speech using ElevenLabs.
    """
    if not request.text:
        raise HTTPException(status_code=400, detail="Text is required for speech synthesis")

    if not secret_is_configured(settings.ELEVENLABS_API_KEY):
        raise HTTPException(status_code=503, detail="ElevenLabs API key is not configured for speech synthesis")
    
    speech_service = SpeechService()
    
    # Generate speech as base64
    try:
        audio_base64 = await speech_service.text_to_speech_base64(
            text=request.text,
            language=request.language
        )
    except SpeechProviderError as exc:
        if exc.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="Voice generation is temporarily at its ElevenLabs usage limit. Please read the response text and try again later.",
            ) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    
    if audio_base64:
        return {
            "audio_base64": audio_base64,
            "format": "mp3",
            "note": "Audio generated using ElevenLabs"
        }
    raise HTTPException(status_code=502, detail="ElevenLabs returned no audio data")
