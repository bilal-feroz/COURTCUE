"""Glossary persistence helpers: seeding, engine entries, CSV / Google Sheets import."""

from __future__ import annotations

import csv
import io
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engine.types import TermEntry, TermSource
from ..models import Glossary, GlossaryTerm, InterpretingSession, User
from ..samples import SAMPLE_KEYS, load_sample

DEFAULT_USER_ID = 1
REUSABLE_NAME = "My verified terms"

CSV_FIELDS = [
    "term", "target_equivalent", "definition", "long_definition", "pronunciation", "category",
    "context", "abbreviation", "expansion", "aliases", "context_keywords", "requires_context",
    "verification", "source",
]


class ImportError_(ValueError):
    """Raised for user-facing import problems (bad URL, bad CSV)."""


def ensure_seed(db: Session) -> None:
    """Default user, the reusable glossary and the three sample glossaries."""
    user = db.get(User, DEFAULT_USER_ID)
    if not user:
        db.add(User(id=DEFAULT_USER_ID, display_name="Interpreter"))
        db.flush()
    reusable_glossary(db)
    for key in SAMPLE_KEYS:
        sample_glossary(db, key)
    db.commit()


def reusable_glossary(db: Session) -> Glossary:
    g = db.scalar(select(Glossary).where(Glossary.user_id == DEFAULT_USER_ID, Glossary.is_reusable.is_(True)))
    if not g:
        g = Glossary(
            user_id=DEFAULT_USER_ID,
            name=REUSABLE_NAME,
            category="general",
            description="Terms you verified after earlier sessions. Consulted after the session glossary, before AI.",
            is_reusable=True,
            origin="review",
        )
        db.add(g)
        db.flush()
    return g


def sample_glossary(db: Session, key: str) -> Glossary:
    data = load_sample(key)
    g = db.scalar(select(Glossary).where(Glossary.origin == "sample", Glossary.name == data["name"]))
    if g:
        return g
    g = Glossary(
        user_id=DEFAULT_USER_ID,
        name=data["name"],
        category=data["category"],
        source_lang=data["source_lang"],
        target_lang=data["target_lang"],
        description=data["description"],
        origin="sample",
    )
    db.add(g)
    db.flush()
    for t in data["terms"]:
        db.add(_term_from_dict(g.id, t, default_source=data.get("source", "")))
    db.flush()
    return g


def _as_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if not value:
        return []
    return [v.strip() for v in str(value).replace(";", "|").split("|") if v.strip()]


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _term_from_dict(glossary_id: int, t: dict, default_source: str = "") -> GlossaryTerm:
    term = str(t.get("term", "")).strip()
    if not term:
        raise ImportError_("Every row needs a 'term'.")
    verification = str(t.get("verification") or "unverified").strip().lower()
    if verification not in {"verified", "unverified", "needs_review"}:
        verification = "unverified"
    return GlossaryTerm(
        glossary_id=glossary_id,
        term=term[:200],
        target_equivalent=str(t.get("target_equivalent", "")).strip()[:300],
        definition=str(t.get("definition", "")).strip()[:200],
        long_definition=str(t.get("long_definition", "")).strip(),
        pronunciation=str(t.get("pronunciation", "")).strip()[:200],
        category=str(t.get("category", "")).strip()[:64],
        context=str(t.get("context", "")).strip(),
        abbreviation=str(t.get("abbreviation", "")).strip()[:32],
        expansion=str(t.get("expansion", "")).strip()[:200],
        aliases=_as_list(t.get("aliases")),
        context_keywords=_as_list(t.get("context_keywords")),
        requires_context=_as_bool(t.get("requires_context", False)),
        verification=verification,
        source=str(t.get("source") or default_source).strip()[:200],
    )


def entries_for_session(db: Session, session: InterpretingSession) -> list[TermEntry]:
    """Session glossary first, then the interpreter's reusable glossary."""
    entries: list[TermEntry] = []
    if session.glossary_id:
        g = db.get(Glossary, session.glossary_id)
        if g:
            entries += [to_entry(t, g, TermSource.SESSION_GLOSSARY) for t in g.terms]
    reusable = reusable_glossary(db)
    if reusable.id != session.glossary_id:
        entries += [to_entry(t, reusable, TermSource.REUSABLE_GLOSSARY) for t in reusable.terms]
    return entries


def to_entry(t: GlossaryTerm, g: Glossary, origin: TermSource) -> TermEntry:
    return TermEntry(
        id=t.id,
        term=t.term,
        target_equivalent=t.target_equivalent,
        definition=t.definition,
        long_definition=t.long_definition,
        pronunciation=t.pronunciation,
        category=t.category,
        context=t.context,
        abbreviation=t.abbreviation,
        expansion=t.expansion,
        aliases=list(t.aliases or []),
        context_keywords=list(t.context_keywords or []),
        requires_context=bool(t.requires_context),
        verification=t.verification,
        source=t.source or g.name,
        origin=origin,
        domain=g.category,
    )


def hotwords(entries: list[TermEntry], limit: int = 60) -> list[str]:
    out: list[str] = []
    for e in entries:
        out.append(e.term)
        if e.abbreviation:
            out.append(e.abbreviation)
    return list(dict.fromkeys(out))[:limit]


# --- import ---------------------------------------------------------------

def parse_csv(text: str) -> list[dict]:
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "term" not in [f.strip().lower() for f in reader.fieldnames]:
        raise ImportError_("CSV needs a header row with at least a 'term' column.")
    rows = []
    for row in reader:
        clean = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if clean.get("term"):
            rows.append(clean)
    if not rows:
        raise ImportError_("No rows with a term were found.")
    if len(rows) > 2000:
        raise ImportError_("Glossaries are limited to 2000 terms per import.")
    return rows


def import_rows(db: Session, glossary: Glossary, rows: list[dict], source: str) -> int:
    for r in rows:
        db.add(_term_from_dict(glossary.id, r, default_source=source))
    db.flush()
    return len(rows)


def to_csv(glossary: Glossary) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    w.writeheader()
    for t in glossary.terms:
        w.writerow({
            "term": t.term, "target_equivalent": t.target_equivalent, "definition": t.definition,
            "long_definition": t.long_definition, "pronunciation": t.pronunciation, "category": t.category,
            "context": t.context, "abbreviation": t.abbreviation, "expansion": t.expansion,
            "aliases": "|".join(t.aliases or []), "context_keywords": "|".join(t.context_keywords or []),
            "requires_context": "yes" if t.requires_context else "", "verification": t.verification,
            "source": t.source,
        })
    return buf.getvalue()


def sheet_csv_url(url: str) -> str:
    """Turn a Google Sheets share/edit/publish URL into its CSV export URL.

    Only docs.google.com spreadsheets are accepted, so this endpoint cannot be
    used to make the server fetch arbitrary URLs.
    """
    p = urlparse(url.strip())
    if p.scheme != "https" or p.netloc != "docs.google.com" or "/spreadsheets/" not in p.path:
        raise ImportError_("Paste a https://docs.google.com/spreadsheets/... link.")
    parts = p.path.split("/")
    query = parse_qs(p.query)
    if "/d/e/" in p.path:  # "Publish to web" link
        doc = parts[parts.index("e") + 1]
        gid = query.get("gid", ["0"])[0]
        return f"https://docs.google.com/spreadsheets/d/e/{doc}/pub?output=csv&gid={gid}"
    try:
        doc = parts[parts.index("d") + 1]
    except (ValueError, IndexError) as e:
        raise ImportError_("Could not find the spreadsheet id in that link.") from e
    gid = query.get("gid", [None])[0] or (p.fragment.split("gid=")[-1] if "gid=" in p.fragment else "0")
    return f"https://docs.google.com/spreadsheets/d/{doc}/export?format=csv&gid={gid}"


async def fetch_sheet(url: str) -> str:
    csv_url = sheet_csv_url(url)
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        r = await client.get(csv_url)
    if r.status_code in (401, 403) or "text/html" in r.headers.get("content-type", ""):
        raise ImportError_(
            "Google returned a sign-in page. Share the sheet as 'Anyone with the link can view' "
            "or use File → Share → Publish to web → CSV."
        )
    if r.status_code != 200:
        raise ImportError_(f"Google Sheets returned HTTP {r.status_code}.")
    return r.text
