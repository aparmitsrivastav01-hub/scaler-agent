import asyncio
import base64
import httpx
from typing import Optional

from elevenlabs import ElevenLabs
from elevenlabs.core import ApiError
from app.core.config import secret_is_configured, settings


class SpeechProviderError(RuntimeError):
    """Provider failure with redacted diagnostic text safe for API responses."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class SpeechService:
    """Speech recognition through Gemini and speech generation through ElevenLabs."""

    def __init__(self):
        self.api_key = settings.ELEVENLABS_API_KEY
        self.enabled = secret_is_configured(self.api_key)
        self.client = ElevenLabs(api_key=self.api_key) if self.enabled else None

    async def text_to_speech(
        self,
        text: str,
        voice_id: str = settings.ELEVENLABS_VOICE_ID,
        language: str = "hi",
    ) -> Optional[bytes]:
        if not self.enabled or not self.client:
            return None
        try:
            def generate_audio() -> bytes:
                audio = self.client.generate(
                    text=text,
                    voice=voice_id,
                    model="eleven_multilingual_v2",
                    output_format="mp3_44100_128",
                )
                return b"".join(audio)

            return await asyncio.wait_for(asyncio.to_thread(generate_audio), timeout=45)
        except ApiError as exc:
            detail = exc.body
            if isinstance(detail, dict):
                detail = detail.get("detail", detail.get("message", detail))
                if isinstance(detail, dict):
                    detail = detail.get("message", detail)
            message = str(detail or "Provider rejected the request").replace(self.api_key, "[REDACTED]")
            raise SpeechProviderError(
                f"ElevenLabs API returned HTTP {exc.status_code}: {message[:1000]}",
                status_code=exc.status_code,
            ) from None
        except Exception as exc:
            raise SpeechProviderError(f"ElevenLabs request failed ({type(exc).__name__})") from None

    async def speech_to_text(
        self,
        audio_data: bytes,
        mime_type: str = "audio/webm",
        language: str = "hi",
    ) -> Optional[str]:
        """Transcribe captured speech using the already configured Gemini key."""
        if not secret_is_configured(settings.GEMINI_API_KEY) or not audio_data:
            return None
        prompt = (
            f"Transcribe the spoken audio verbatim. The speaker may use Hindi, English, "
            f"or Hinglish; their selected language is {language}. Preserve medicine names "
            "and quantities. Return only the transcription, with no commentary."
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
        payload = {"contents": [{"role": "user", "parts": [
            {"text": prompt},
            {"inlineData": {"mimeType": mime_type, "data": base64.b64encode(audio_data).decode("ascii")}},
        ]}]}
        try:
            async with httpx.AsyncClient(timeout=35, trust_env=False) as client:
                response = await client.post(url, headers={"x-goog-api-key": settings.GEMINI_API_KEY}, json=payload)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get("error", {}).get("message", "Provider rejected the request")
            except Exception:
                detail = "Provider rejected the request"
            detail = str(detail).replace(settings.GEMINI_API_KEY, "[REDACTED]")
            raise SpeechProviderError(
                f"Gemini STT returned HTTP {exc.response.status_code}: {detail}",
                status_code=exc.response.status_code,
            ) from None
        except httpx.RequestError as exc:
            raise SpeechProviderError(f"Gemini STT request failed ({type(exc).__name__})") from None
        candidates = response.json().get("candidates", [])
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        return " ".join(part.get("text", "") for part in parts if part.get("text")).strip() or None

    def get_available_voices(self) -> list:
        if not self.enabled or not self.client:
            return []
        try:
            return self.client.voices.get_all().voices
        except Exception as exc:
            print(f"Error fetching voices ({type(exc).__name__})")
            return []

    async def text_to_speech_base64(
        self,
        text: str,
        voice_id: str = settings.ELEVENLABS_VOICE_ID,
        language: str = "hi",
    ) -> Optional[str]:
        audio_bytes = await self.text_to_speech(text, voice_id, language)
        return base64.b64encode(audio_bytes).decode("utf-8") if audio_bytes else None
