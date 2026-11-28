"""Post-session review: verify unknown terms and grow the reusable glossary."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..live.runtime import _RUNTIMES
from ..models import DetectedTerm, Glossary, GlossaryTerm, InterpretingSession, UnknownTerm
from ..schemas import AddToGlossary, UnknownPatch
from ..services.glossary import reusable_glossary

router = APIRouter(prefix="/api", tags=["review"])


def _out(u: UnknownTerm, db: Session) -> dict:
    # When Claude identified the term, its spelling may differ from what the
    # recogniser heard ("levitiracetam" → "levetiracetam"); offer it in review.
    detected = db.get(DetectedTerm, u.detected_term_id) if u.detected_term_id else None
    ai_term = detected.card.get("term", "") if detected and detected.card.get("kind") == "ai" else ""
    return {
        "ai_term": ai_term,
        "id": u.id, "session_id": u.session_id, "surface": u.surface, "guessed_category": u.guessed_category,
        "reason": u.reason, "ai_definition": u.ai_definition, "ai_equivalent": u.ai_equivalent,
        "ai_pronunciation": u.ai_pronunciation, "ai_confidence": u.ai_confidence, "ai_model": u.ai_model,
        "status": u.status, "saved_by_user": u.saved_by_user, "verified_definition": u.verified_definition,
        "verified_equivalent": u.verified_equivalent, "verified_pronunciation": u.verified_pronunciation,
        "snippet": u.snippet, "added_term_id": u.added_term_id, "created_at": u.created_at.isoformat(),
    }


@router.get("/review/unknown")
def list_unknown(session_id: int | None = None, status: str | None = None, db: Session = Depends(get_db)):
    q = select(UnknownTerm).order_by(UnknownTerm.id.desc())
    if session_id is not None:
        q = q.where(UnknownTerm.session_id == session_id)
    if status:
        q = q.where(UnknownTerm.status == status)
    return [_out(u, db) for u in db.scalars(q).all()]


@router.patch("/unknown/{unknown_id}")
def update_unknown(unknown_id: int, body: UnknownPatch, db: Session = Depends(get_db)):
    u = db.get(UnknownTerm, unknown_id)
    if not u:
        raise HTTPException(404, "Not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(u, k, v)
    db.commit()
    return _out(u, db)


@router.post("/unknown/{unknown_id}/add-to-glossary")
def add_to_glossary(unknown_id: int, body: AddToGlossary, db: Session = Depends(get_db)):
    """The interpreter-verified version becomes a real glossary term.

    Only what the interpreter typed or confirmed is stored as `verified`. An AI
    draft that was not edited is still stored, but as `needs_review`.
    """
    u = db.get(UnknownTerm, unknown_id)
    if not u:
        raise HTTPException(404, "Not found")
    g = db.get(Glossary, body.glossary_id) if body.glossary_id else reusable_glossary(db)
    if not g:
        raise HTTPException(404, "Glossary not found")
    definition = body.definition or u.verified_definition
    equivalent = body.target_equivalent or u.verified_equivalent
    human_verified = bool(definition)
    if not definition:
        definition = u.ai_definition
    if not equivalent:
        equivalent = u.ai_equivalent
    if not definition and not equivalent:
        raise HTTPException(422, "Add a definition or a target-language equivalent first")
    session = db.get(InterpretingSession, u.session_id)
    t = GlossaryTerm(
        glossary_id=g.id,
        term=(body.term or u.surface).strip(),
        definition=definition,
        long_definition=definition,
        target_equivalent=equivalent,
        pronunciation=body.pronunciation or u.verified_pronunciation or u.ai_pronunciation,
        category=body.category or u.guessed_category,
        verification="verified" if human_verified else "needs_review",
        source=f"Verified by interpreter after '{session.name}'" if human_verified and session else "AI draft, review pending",
    )
    db.add(t)
    db.flush()
    u.status = "added"
    u.added_term_id = t.id
    db.commit()
    for sid, rt in list(_RUNTIMES.items()):
        if rt.status in ("ready", "ended", "interrupted"):
            _RUNTIMES.pop(sid, None)
    return {"term_id": t.id, "glossary_id": g.id, "verification": t.verification, "unknown": _out(u, db)}


@router.delete("/unknown/{unknown_id}", status_code=204)
def dismiss_unknown(unknown_id: int, db: Session = Depends(get_db)):
    u = db.get(UnknownTerm, unknown_id)
    if not u:
        raise HTTPException(404, "Not found")
    db.delete(u)
    db.commit()
