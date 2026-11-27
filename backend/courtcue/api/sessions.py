"""Sessions: setup, settings, summary, and deletion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..live.runtime import build_summary, drop_runtime, get_runtime, sample_session_name
from ..models import Glossary, InterpretingSession
from ..samples import SAMPLE_KEYS, load_sample
from ..schemas import SessionCreate, SessionOut, SessionUpdate
from ..services.glossary import DEFAULT_USER_ID, sample_glossary

router = APIRouter(prefix="/api", tags=["sessions"])


@router.get("/samples")
def list_samples(db: Session = Depends(get_db)):
    out = []
    for key in SAMPLE_KEYS:
        data = load_sample(key)
        g = sample_glossary(db, key)
        out.append({
            "key": key, "name": data["name"], "session_name": data["session_name"], "category": data["category"],
            "source_lang": data["source_lang"], "target_lang": data["target_lang"],
            "description": data["description"], "term_count": len(g.terms), "glossary_id": g.id,
        })
    db.commit()
    return out


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(body: SessionCreate, db: Session = Depends(get_db)):
    glossary_id = body.glossary_id
    category = body.category
    if body.sample_key:
        g = sample_glossary(db, body.sample_key)
        glossary_id, category = g.id, g.category
    if glossary_id is not None:
        g = db.get(Glossary, glossary_id)
        if not g:
            raise HTTPException(404, "Glossary not found")
        if category == "general":
            category = g.category
    s = InterpretingSession(
        user_id=DEFAULT_USER_ID, name=body.name, category=category, source_lang=body.source_lang,
        target_lang=body.target_lang, glossary_id=glossary_id, density=body.density,
        save_unknown=body.save_unknown, use_ai=body.use_ai, status="ready",
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@router.post("/sessions/quickstart/{sample_key}", response_model=SessionOut, status_code=201)
def quickstart(sample_key: str, db: Session = Depends(get_db)):
    if sample_key not in SAMPLE_KEYS:
        raise HTTPException(404, "Unknown sample")
    return create_session(SessionCreate(name=sample_session_name(sample_key), sample_key=sample_key), db)


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    return db.scalars(select(InterpretingSession).order_by(InterpretingSession.id.desc())).all()


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: int, db: Session = Depends(get_db)):
    s = db.get(InterpretingSession, session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    return s


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def update_session(session_id: int, body: SessionUpdate, db: Session = Depends(get_db)):
    s = db.get(InterpretingSession, session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    if s.status in ("live", "paused"):
        raise HTTPException(409, "End the session before changing its settings")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    db.commit()
    drop_runtime(session_id)  # rebuild the engine with the new settings next time
    db.refresh(s)
    return s


@router.get("/sessions/{session_id}/summary")
def session_summary(session_id: int, db: Session = Depends(get_db)):
    if not db.get(InterpretingSession, session_id):
        raise HTTPException(404, "Session not found")
    return build_summary(session_id)


@router.post("/sessions/{session_id}/end")
async def end_session(session_id: int, db: Session = Depends(get_db)):
    """End from the companion if the glasses disconnected mid-session."""
    if not db.get(InterpretingSession, session_id):
        raise HTTPException(404, "Session not found")
    return await get_runtime(session_id).end()


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db)):
    s = db.get(InterpretingSession, session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    drop_runtime(session_id)
    db.delete(s)  # cascades to detected terms, unknown terms and events
    db.commit()


@router.delete("/data/sessions", status_code=204)
def delete_all_sessions(db: Session = Depends(get_db)):
    for s in db.scalars(select(InterpretingSession)).all():
        drop_runtime(s.id)
        db.delete(s)
    db.commit()
