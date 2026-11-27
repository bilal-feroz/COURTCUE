"""Glossaries and terms: manual entry, CSV and Google Sheets import, export."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..live.runtime import _RUNTIMES
from ..models import Glossary, GlossaryTerm
from ..schemas import CsvImport, GlossaryCreate, GlossaryOut, SheetImport, TermIn, TermOut, TermPatch
from ..services.glossary import DEFAULT_USER_ID, ImportError_, fetch_sheet, import_rows, parse_csv, to_csv

router = APIRouter(prefix="/api", tags=["glossaries"])


def _out(g: Glossary) -> GlossaryOut:
    o = GlossaryOut.model_validate(g)
    o.term_count = len(g.terms)
    return o


def _invalidate(glossary_id: int) -> None:
    # Live sessions keep their engine; a ready session rebuilds on next connect.
    for sid, rt in list(_RUNTIMES.items()):
        if rt.status == "ready" and rt.meta.get("glossary_id") == glossary_id:
            _RUNTIMES.pop(sid, None)


@router.get("/glossaries", response_model=list[GlossaryOut])
def list_glossaries(db: Session = Depends(get_db)):
    return [_out(g) for g in db.scalars(select(Glossary).order_by(Glossary.is_reusable.desc(), Glossary.id)).all()]


@router.post("/glossaries", response_model=GlossaryOut, status_code=201)
def create_glossary(body: GlossaryCreate, db: Session = Depends(get_db)):
    g = Glossary(user_id=DEFAULT_USER_ID, origin="manual", **body.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    return _out(g)


@router.get("/glossaries/{glossary_id}")
def get_glossary(glossary_id: int, db: Session = Depends(get_db)):
    g = db.get(Glossary, glossary_id)
    if not g:
        raise HTTPException(404, "Glossary not found")
    return {"glossary": _out(g), "terms": [TermOut.model_validate(t) for t in g.terms]}


@router.delete("/glossaries/{glossary_id}", status_code=204)
def delete_glossary(glossary_id: int, db: Session = Depends(get_db)):
    g = db.get(Glossary, glossary_id)
    if not g:
        raise HTTPException(404, "Glossary not found")
    if g.is_reusable:
        raise HTTPException(400, "The reusable glossary can be emptied but not deleted")
    db.delete(g)
    db.commit()
    _invalidate(glossary_id)


@router.post("/glossaries/{glossary_id}/terms", response_model=TermOut, status_code=201)
def add_term(glossary_id: int, body: TermIn, db: Session = Depends(get_db)):
    if not db.get(Glossary, glossary_id):
        raise HTTPException(404, "Glossary not found")
    t = GlossaryTerm(glossary_id=glossary_id, **body.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    _invalidate(glossary_id)
    return t


@router.patch("/terms/{term_id}", response_model=TermOut)
def update_term(term_id: int, body: TermPatch, db: Session = Depends(get_db)):
    t = db.get(GlossaryTerm, term_id)
    if not t:
        raise HTTPException(404, "Term not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    _invalidate(t.glossary_id)
    return t


@router.delete("/terms/{term_id}", status_code=204)
def delete_term(term_id: int, db: Session = Depends(get_db)):
    t = db.get(GlossaryTerm, term_id)
    if not t:
        raise HTTPException(404, "Term not found")
    gid = t.glossary_id
    db.delete(t)
    db.commit()
    _invalidate(gid)


@router.post("/glossaries/{glossary_id}/import")
def import_csv(glossary_id: int, body: CsvImport, db: Session = Depends(get_db)):
    g = db.get(Glossary, glossary_id)
    if not g:
        raise HTTPException(404, "Glossary not found")
    try:
        n = import_rows(db, g, parse_csv(body.csv), source=f"Imported CSV ({g.name})")
    except ImportError_ as e:
        raise HTTPException(422, str(e)) from e
    db.commit()
    _invalidate(glossary_id)
    return {"imported": n, "glossary_id": g.id}


@router.post("/glossaries/import-sheet")
async def import_sheet(body: SheetImport, db: Session = Depends(get_db)):
    try:
        rows = parse_csv(await fetch_sheet(body.url))
    except ImportError_ as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Could not reach Google Sheets: {e}") from e
    if body.glossary_id:
        g = db.get(Glossary, body.glossary_id)
        if not g:
            raise HTTPException(404, "Glossary not found")
    else:
        g = Glossary(user_id=DEFAULT_USER_ID, name=body.name or "Google Sheet glossary", category=body.category, origin="google_sheet")
        db.add(g)
        db.flush()
    n = import_rows(db, g, rows, source="Google Sheet import")
    db.commit()
    _invalidate(g.id)
    return {"imported": n, "glossary_id": g.id}


@router.get("/glossaries/{glossary_id}/export.csv", response_class=PlainTextResponse)
def export_csv(glossary_id: int, db: Session = Depends(get_db)):
    g = db.get(Glossary, glossary_id)
    if not g:
        raise HTTPException(404, "Glossary not found")
    return PlainTextResponse(to_csv(g), media_type="text/csv; charset=utf-8")
