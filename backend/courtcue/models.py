"""Persistent data model.

Privacy rule baked into the schema: there is no table for transcripts or audio.
We store terminology events (what term, when, how confident) and, only for
unknown or saved terms, a short context snippet the interpreter can review.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), default="Interpreter")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    glossaries: Mapped[list[Glossary]] = relationship(back_populates="owner")
    sessions: Mapped[list[InterpretingSession]] = relationship(back_populates="owner")


class Glossary(Base):
    __tablename__ = "glossaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(32), default="general")  # medical|legal|conference|general
    source_lang: Mapped[str] = mapped_column(String(8), default="en")
    target_lang: Mapped[str] = mapped_column(String(8), default="ar")
    description: Mapped[str] = mapped_column(Text, default="")
    # A reusable glossary is the interpreter's own verified terminology. It is
    # consulted after the session glossary and before any AI fallback.
    is_reusable: Mapped[bool] = mapped_column(Boolean, default=False)
    origin: Mapped[str] = mapped_column(String(32), default="manual")  # sample|manual|csv|google_sheet|review
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(back_populates="glossaries")
    terms: Mapped[list[GlossaryTerm]] = relationship(
        back_populates="glossary", cascade="all, delete-orphan", order_by="GlossaryTerm.id"
    )


class GlossaryTerm(Base):
    __tablename__ = "glossary_terms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    glossary_id: Mapped[int] = mapped_column(ForeignKey("glossaries.id", ondelete="CASCADE"), index=True)
    term: Mapped[str] = mapped_column(String(200))
    target_equivalent: Mapped[str] = mapped_column(String(300), default="")
    # Lens text: keep it to roughly five to eight words.
    definition: Mapped[str] = mapped_column(String(200), default="")
    # Longer explanation for the detail view.
    long_definition: Mapped[str] = mapped_column(Text, default="")
    pronunciation: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(64), default="")  # e.g. procedure, medication, court order
    context: Mapped[str] = mapped_column(Text, default="")  # usage note
    abbreviation: Mapped[str] = mapped_column(String(32), default="")
    expansion: Mapped[str] = mapped_column(String(200), default="")
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Words that, when heard nearby, indicate this sense of an ambiguous term.
    context_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Set for ordinary words with a technical sense ("plant", "consideration"):
    # they only surface when a context keyword is heard nearby.
    requires_context: Mapped[bool] = mapped_column(Boolean, default=False)
    verification: Mapped[str] = mapped_column(String(24), default="unverified")  # verified|unverified|needs_review
    source: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    glossary: Mapped[Glossary] = relationship(back_populates="terms")


class InterpretingSession(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    glossary_id: Mapped[int | None] = mapped_column(ForeignKey("glossaries.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(32), default="general")
    source_lang: Mapped[str] = mapped_column(String(8), default="en")
    target_lang: Mapped[str] = mapped_column(String(8), default="ar")
    density: Mapped[str] = mapped_column(String(16), default="standard")  # minimal|standard|detailed
    save_unknown: Mapped[bool] = mapped_column(Boolean, default=True)
    use_ai: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="ready")  # ready|live|paused|ended|interrupted
    # live_mic: real microphone + STT. demo_script: scripted transcript events.
    # demo_audio: a prepared recording streamed through the real STT pipeline.
    # typed: text typed into the console for testing (never shown as speech).
    mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_seconds: Mapped[float] = mapped_column(Float, default=0.0)

    owner: Mapped[User] = relationship(back_populates="sessions")
    glossary: Mapped[Glossary | None] = relationship()
    detected_terms: Mapped[list[DetectedTerm]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="DetectedTerm.id"
    )
    unknown_terms: Mapped[list[UnknownTerm]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="UnknownTerm.id"
    )
    events: Mapped[list[SessionEvent]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="SessionEvent.id"
    )


class DetectedTerm(Base):
    __tablename__ = "detected_terms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    glossary_term_id: Mapped[int | None] = mapped_column(
        ForeignKey("glossary_terms.id", ondelete="SET NULL"), nullable=True
    )
    surface: Mapped[str] = mapped_column(String(200))  # what the recogniser produced
    term: Mapped[str] = mapped_column(String(200))  # canonical term shown on the lens
    match_type: Mapped[str] = mapped_column(String(24))  # exact|alias|abbreviation|fuzzy|unknown
    source: Mapped[str] = mapped_column(String(24))  # session_glossary|reusable_glossary|ai|none
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    verification: Mapped[str] = mapped_column(String(24), default="unverified")
    offset_s: Mapped[float] = mapped_column(Float, default=0.0)  # seconds since session start
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    card: Mapped[dict] = mapped_column(JSON, default=dict)  # exactly what the lens showed
    snippet: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[InterpretingSession] = relationship(back_populates="detected_terms")


class UnknownTerm(Base):
    __tablename__ = "unknown_terms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    detected_term_id: Mapped[int | None] = mapped_column(
        ForeignKey("detected_terms.id", ondelete="SET NULL"), nullable=True
    )
    surface: Mapped[str] = mapped_column(String(200))
    guessed_category: Mapped[str] = mapped_column(String(64), default="")
    reason: Mapped[str] = mapped_column(String(120), default="")  # why the engine flagged it
    ai_definition: Mapped[str] = mapped_column(String(300), default="")
    ai_equivalent: Mapped[str] = mapped_column(String(300), default="")
    ai_pronunciation: Mapped[str] = mapped_column(String(200), default="")
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    ai_model: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|added|dismissed
    saved_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_definition: Mapped[str] = mapped_column(String(300), default="")
    verified_equivalent: Mapped[str] = mapped_column(String(300), default="")
    verified_pronunciation: Mapped[str] = mapped_column(String(200), default="")
    snippet: Mapped[str | None] = mapped_column(String(240), nullable=True)
    added_term_id: Mapped[int | None] = mapped_column(
        ForeignKey("glossary_terms.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[InterpretingSession] = relationship(back_populates="unknown_terms")


class SessionEvent(Base):
    __tablename__ = "session_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(32))  # started|paused|resumed|ended|command|saved|error|...
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[InterpretingSession] = relationship(back_populates="events")
