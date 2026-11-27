"""COURTCUE backend entry point.

    uvicorn courtcue.main:app --host 0.0.0.0 --port 8787
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .ai import make_explainer
from .api import glossaries, live, review, sessions
from .config import BACKEND_DIR, settings
from .db import SessionLocal, init_db
from .services.glossary import ensure_seed
from .stt import make_provider

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("courtcue")

RETENTION_POLICY = {
    "summary": "COURTCUE stores terminology events, not conversations.",
    "audio": "Microphone audio is streamed to this COURTCUE server only while a session is live and not paused. "
             "It is held in memory just long enough to recognise each phrase and is never written to disk.",
    "transcripts": "Recognised text is not stored. It is matched against your glossary and discarded.",
    "stored": [
        "Each detected term: the term, what the recogniser heard, time offset, confidence, and the card shown.",
        "For unknown terms and terms you save: a context snippet of at most about a dozen words "
        "(turn off with COURTCUE_KEEP_SNIPPETS=false).",
        "Session events: start, pause, resume, end, commands used.",
    ],
    "third_parties": [
        "Speech recognition runs locally (faster-whisper) by default. If the server is configured for Deepgram, "
        "live audio is sent to Deepgram for recognition.",
        "If AI explanations are on, only the unknown term and the single sentence it appeared in are sent to "
        "Anthropic's Claude API. Nothing else from the session is sent.",
    ],
    "deletion": "Delete any session (and everything recorded for it) from the session review screen, "
                "or all sessions at once from Settings. Deletion is permanent.",
    "encryption": "Traffic is encrypted only if you serve the backend over HTTPS/WSS. A plain LAN demo setup is not encrypted.",
    "not_advice": "COURTCUE is terminology support for interpreters. It is not medical or legal advice.",
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        ensure_seed(db)
    provider = make_provider()
    if hasattr(provider, "warm_up") and provider.available:
        # Load the recogniser in the background so the first live phrase is fast.
        asyncio.create_task(provider.warm_up())
    log.info("COURTCUE %s · STT=%s (%s) · AI=%s", __version__, provider.name,
             "ready" if provider.available else provider.unavailable_reason, make_explainer().name)
    yield


app = FastAPI(title="COURTCUE", version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
    max_age=86400,
)
app.include_router(sessions.router)
app.include_router(glossaries.router)
app.include_router(review.router)
app.include_router(live.router)


@app.get("/api/health")
def health():
    provider = make_provider()
    explainer = make_explainer()
    return {
        "ok": True,
        "version": __version__,
        "stt": {"provider": provider.name, "available": provider.available, "message": provider.unavailable_reason},
        "ai": {"provider": explainer.name, "available": explainer.available,
               "model": settings.claude_model if explainer.available else None},
    }


@app.get("/api/privacy")
def privacy():
    return RETENTION_POLICY


# Serve the built glasses/companion web app from the same origin when present,
# so a single URL works for the simulator, the phone and the desktop console.
_DIST = Path(BACKEND_DIR).parent / "glasses" / "dist"
if _DIST.exists():
    app.mount("/app", StaticFiles(directory=_DIST, html=True), name="app")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/")
