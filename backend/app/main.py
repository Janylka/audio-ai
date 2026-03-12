"""
FastAPI application entry point.

Run locally:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

The application exposes:
    GET  /api/v1/health           — Health check
    POST /api/v1/voice/transcribe — ASR (audio → text)
    POST /api/v1/voice/synthesize — TTS (text → audio stream)
    POST /api/v1/voice/process    — Full pipeline (audio → audio)
    WS   /api/v1/voice/ws         — Real-time WebSocket pipeline
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.voice import router as voice_router
from app.core.config import settings

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Voice AI Assistant — Backend",
    description=(
        "Backend for a voice-driven leisure-planning AI assistant. "
        "Integrates OpenAI Whisper (ASR), GPT-4o via LangChain + MCP Playwright "
        "(web search), and ElevenLabs (TTS)."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# CORS — allow the React / Vue frontend to call this API
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
API_PREFIX = "/api/v1"

app.include_router(health_router, prefix=API_PREFIX)
app.include_router(voice_router, prefix=API_PREFIX)

# ---------------------------------------------------------------------------
# Root redirect to docs (convenience)
# ---------------------------------------------------------------------------


@app.get("/", include_in_schema=False)
async def root():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/docs")
