"""Bundled sample glossaries (medical, legal, conference)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..engine.types import TermEntry, TermSource

SAMPLES_DIR = Path(__file__).resolve().parent
SAMPLE_KEYS = ("medical", "legal", "conference")


@lru_cache(maxsize=None)
def load_sample(key: str) -> dict:
    if key not in SAMPLE_KEYS:
        raise KeyError(key)
    return json.loads((SAMPLES_DIR / f"{key}.json").read_text(encoding="utf-8"))


def entries_from_sample(key: str, start_id: int = 1, origin: TermSource = TermSource.SESSION_GLOSSARY) -> list[TermEntry]:
    """Engine entries straight from the JSON, for tests and offline use."""
    data = load_sample(key)
    out = []
    for i, t in enumerate(data["terms"]):
        out.append(
            TermEntry(
                id=start_id + i,
                term=t["term"],
                target_equivalent=t.get("target_equivalent", ""),
                definition=t.get("definition", ""),
                long_definition=t.get("long_definition", ""),
                pronunciation=t.get("pronunciation", ""),
                category=t.get("category", ""),
                context=t.get("context", ""),
                abbreviation=t.get("abbreviation", ""),
                expansion=t.get("expansion", ""),
                aliases=list(t.get("aliases", [])),
                context_keywords=list(t.get("context_keywords", [])),
                requires_context=bool(t.get("requires_context", False)),
                verification=t.get("verification", "unverified"),
                source=data.get("source", ""),
                origin=origin,
                domain=data["category"],
            )
        )
    return out
