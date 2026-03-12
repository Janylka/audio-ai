"""
ASR Service — Speech-to-Text via OpenAI Whisper API.

Accepts raw audio bytes (webm / mp3 / wav / ogg / m4a)
and returns the transcribed text string.
"""
import logging
from io import BytesIO

from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

# Reuse a single async client across requests
_client = AsyncOpenAI(api_key=settings.openai_api_key)


async def transcribe_audio(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    """
    Transcribe audio using OpenAI Whisper API.

    Args:
        audio_bytes: Raw audio file contents.
        filename:    Original filename (used to hint the format to Whisper).

    Returns:
        Transcribed text string.

    Raises:
        openai.OpenAIError: On API failure.
    """
    logger.info("Transcribing audio: %d bytes, filename=%s", len(audio_bytes), filename)

    buffer = BytesIO(audio_bytes)
    buffer.name = filename  # Whisper uses the filename extension to detect format

    response = await _client.audio.transcriptions.create(
        model=settings.whisper_model,
        file=buffer,
        # Do NOT hardcode language so Whisper auto-detects Russian/Kazakh/English
        response_format="text",
    )

    # response is a plain str when response_format="text"
    transcript: str = response.strip()
    logger.info("Transcription result: %r", transcript[:120])
    return transcript
