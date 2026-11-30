import asyncio

import httpx
import pytest

from app.services import speech_service
from app.services.speech_service import SpeechProviderError, SpeechService


def test_stt_provider_error_is_complete_and_redacted(monkeypatch):
    api_key = "test-gemini-secret"
    provider_message = (
        f"Quota exceeded for key {api_key}. Full provider details "
        "continue beyond the old 300 character diagnostic limit."
    )
    request = httpx.Request("POST", "https://example.test/generateContent")
    response = httpx.Response(
        429,
        json={"error": {"message": provider_message}},
        request=request,
    )

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return response

    monkeypatch.setattr(speech_service.settings, "GEMINI_API_KEY", api_key)
    monkeypatch.setattr(speech_service.httpx, "AsyncClient", lambda **_kwargs: FakeClient())

    with pytest.raises(SpeechProviderError) as error:
        asyncio.run(SpeechService().speech_to_text(b"audio", mime_type="audio/mpeg"))

    assert "Full provider details continue beyond the old 300 character diagnostic limit." in str(error.value)
    assert api_key not in str(error.value)
    assert "[REDACTED]" in str(error.value)
