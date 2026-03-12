"""
TTS Service — Text-to-Speech via ElevenLabs REST API.

Uses httpx for direct HTTP calls — no dependency on the ElevenLabs SDK,
which makes the integration explicit and easy to swap out.

Two functions are provided:
  - synthesize_speech()        → returns full audio bytes (for simple use)
  - synthesize_speech_stream() → async generator of chunks (for streaming)
"""
import logging
from typing import AsyncIterator

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"


def _get_headers() -> dict:
    return {
        "xi-api-key": settings.elevenlabs_api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }


def _get_payload(text: str) -> dict:
    return {
        "text": text,
        "model_id": settings.elevenlabs_model_id,
        "voice_settings": {
            "stability": 0.50,
            "similarity_boost": 0.75,
            "style": 0.0,
            "use_speaker_boost": True,
        },
    }


async def synthesize_speech(text: str) -> bytes:
    """
    Convert text to speech and return the full MP3 audio as bytes.

    Args:
        text: The text to synthesize (Russian / Kazakh / English all supported
              with eleven_multilingual_v2 model).

    Returns:
        MP3 audio bytes.

    Raises:
        httpx.HTTPStatusError: On API error (4xx / 5xx).
    """
    url = f"{_ELEVENLABS_BASE}/text-to-speech/{settings.elevenlabs_voice_id}"
    logger.info("Synthesizing speech for text: %r", text[:80])

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, json=_get_payload(text), headers=_get_headers())
        response.raise_for_status()
        audio_bytes = response.content

    logger.info("TTS complete: %d bytes of audio", len(audio_bytes))
    return audio_bytes


async def synthesize_speech_stream(text: str) -> AsyncIterator[bytes]:
    """
    Stream TTS audio chunks as they are produced by ElevenLabs.

    Use this for low-latency playback — the first chunk arrives before
    the full audio is ready.

    Yields:
        Raw MP3 audio bytes chunks.
    """
    url = f"{_ELEVENLABS_BASE}/text-to-speech/{settings.elevenlabs_voice_id}/stream"
    logger.info("Streaming TTS for text: %r", text[:80])

    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST", url, json=_get_payload(text), headers=_get_headers()
        ) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes(chunk_size=4096):
                if chunk:
                    yield chunk
