"""
Voice API routes.

Endpoints
---------
POST /api/v1/voice/transcribe
    Audio file  →  transcript text

POST /api/v1/voice/synthesize
    Text        →  MP3 audio (streaming)

POST /api/v1/voice/process
    Audio file  →  transcript + agent response + MP3 audio (full pipeline)

WS   /api/v1/voice/ws
    WebSocket for real-time interaction:
      client → sends audio chunks, then b"END"
      server → sends JSON events (transcript, response) then binary MP3 chunks
"""
import base64
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.agent import get_agent_response
from app.services.asr import transcribe_audio
from app.services.tts import synthesize_speech, synthesize_speech_stream

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["Voice"])

# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------


class TranscribeResponse(BaseModel):
    transcript: str


class SynthesizeRequest(BaseModel):
    text: str


class ProcessResponse(BaseModel):
    transcript: str
    response: str
    audio_base64: str  # Base64-encoded MP3 — ready for <audio src="data:audio/mpeg;base64,...">


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/webm;codecs=opus",
    "audio/mpeg",
    "audio/mp3",
    "audio/wav",
    "audio/ogg",
    "audio/m4a",
    "audio/mp4",
    "audio/x-m4a",
    "application/octet-stream",  # Some browsers send this for webm
}


async def _read_audio(file: UploadFile) -> tuple[bytes, str]:
    """Read and validate an uploaded audio file."""
    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported media type: {content_type}. "
                   "Send webm, mp3, wav, ogg, or m4a.",
        )
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    return audio_bytes, file.filename or "audio.webm"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post(
    "/transcribe",
    response_model=TranscribeResponse,
    summary="Transcribe audio to text (Whisper)",
)
async def transcribe(
    audio: UploadFile = File(..., description="Audio file (webm/mp3/wav/ogg/m4a)"),
) -> TranscribeResponse:
    """
    Convert uploaded audio to text using OpenAI Whisper.

    The language is auto-detected (supports Russian, Kazakh, English).
    """
    audio_bytes, filename = await _read_audio(audio)
    try:
        transcript = await transcribe_audio(audio_bytes, filename)
    except Exception as exc:
        logger.exception("ASR failed")
        raise HTTPException(status_code=502, detail=f"ASR error: {exc}") from exc
    return TranscribeResponse(transcript=transcript)


@router.post(
    "/synthesize",
    summary="Synthesize text to speech (ElevenLabs streaming)",
    response_class=StreamingResponse,
)
async def synthesize(body: SynthesizeRequest) -> StreamingResponse:
    """
    Convert text to MP3 audio using ElevenLabs.

    Returns a streaming MP3 response so the browser / client can start
    playing audio before the full file is ready.
    """
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Text must not be empty.")

    async def audio_generator():
        try:
            async for chunk in synthesize_speech_stream(body.text):
                yield chunk
        except Exception as exc:
            logger.exception("TTS streaming failed")
            raise HTTPException(status_code=502, detail=f"TTS error: {exc}") from exc

    return StreamingResponse(
        audio_generator(),
        media_type="audio/mpeg",
        headers={"X-Accel-Buffering": "no"},  # Disable Nginx buffering for streaming
    )


@router.post(
    "/process",
    response_model=ProcessResponse,
    summary="Full pipeline: audio → transcript → agent → speech",
)
async def process_voice(
    audio: UploadFile = File(..., description="Audio file recorded by the user"),
) -> ProcessResponse:
    """
    End-to-end voice pipeline:

    1. **ASR** — Transcribe the audio with OpenAI Whisper.
    2. **Agent** — Send transcript to LangChain agent + MCP Playwright
       (browses sxodim.com / ticketon.kz / kino.kz for real events).
    3. **TTS** — Synthesize the agent's answer with ElevenLabs.

    Returns transcript, response text, and MP3 audio as Base64.
    """
    audio_bytes, filename = await _read_audio(audio)

    # Step 1 – ASR
    try:
        transcript = await transcribe_audio(audio_bytes, filename)
    except Exception as exc:
        logger.exception("ASR step failed")
        raise HTTPException(status_code=502, detail=f"ASR error: {exc}") from exc

    if not transcript:
        raise HTTPException(
            status_code=422, detail="Could not transcribe audio. Please speak clearly."
        )

    # Step 2 – Agent
    try:
        agent_response = await get_agent_response(transcript)
    except Exception as exc:
        logger.exception("Agent step failed")
        raise HTTPException(status_code=502, detail=f"Agent error: {exc}") from exc

    # Step 3 – TTS
    try:
        audio_out = await synthesize_speech(agent_response)
    except Exception as exc:
        logger.exception("TTS step failed")
        raise HTTPException(status_code=502, detail=f"TTS error: {exc}") from exc

    return ProcessResponse(
        transcript=transcript,
        response=agent_response,
        audio_base64=base64.b64encode(audio_out).decode(),
    )


# ---------------------------------------------------------------------------
# WebSocket — real-time voice (Bonus)
# ---------------------------------------------------------------------------


@router.websocket("/ws")
async def voice_websocket(websocket: WebSocket) -> None:
    """
    WebSocket endpoint for real-time voice interaction.

    Protocol (client → server):
      - Binary frames: raw audio chunks
      - Text frame "END": signals end of recording

    Protocol (server → client):
      - JSON {"type": "transcript", "text": "..."}    — after ASR
      - JSON {"type": "response",   "text": "..."}    — after agent
      - Binary frames: MP3 audio chunks               — streaming TTS
      - JSON {"type": "audio_end"}                    — TTS complete
      - JSON {"type": "error",      "detail": "..."}  — on failure

    Example flow:
      client  → [binary chunk] × N → "END"
      server  → transcript  → response  → [mp3 chunk] × N → audio_end
    """
    await websocket.accept()
    logger.info("WebSocket connection opened: %s", websocket.client)
    audio_chunks: list[bytes] = []

    try:
        while True:
            message = await websocket.receive()

            # Audio chunk
            if "bytes" in message and message["bytes"]:
                audio_chunks.append(message["bytes"])

            # End-of-recording signal
            elif "text" in message and message["text"] == "END":
                if not audio_chunks:
                    await websocket.send_json(
                        {"type": "error", "detail": "No audio received."}
                    )
                    audio_chunks = []
                    continue

                audio_bytes = b"".join(audio_chunks)
                audio_chunks = []

                # ASR
                try:
                    transcript = await transcribe_audio(audio_bytes)
                    await websocket.send_json({"type": "transcript", "text": transcript})
                except Exception as exc:
                    await websocket.send_json({"type": "error", "detail": f"ASR: {exc}"})
                    continue

                # Agent
                try:
                    response_text = await get_agent_response(transcript)
                    await websocket.send_json({"type": "response", "text": response_text})
                except Exception as exc:
                    await websocket.send_json({"type": "error", "detail": f"Agent: {exc}"})
                    continue

                # TTS streaming
                try:
                    async for chunk in synthesize_speech_stream(response_text):
                        await websocket.send_bytes(chunk)
                    await websocket.send_json({"type": "audio_end"})
                except Exception as exc:
                    await websocket.send_json({"type": "error", "detail": f"TTS: {exc}"})

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: %s", websocket.client)
