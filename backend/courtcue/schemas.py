"""Request/response models for the REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["medical", "legal", "conference", "general"]
Density = Literal["minimal", "standard", "detailed"]


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Category = "general"
    source_lang: str = Field("en", max_length=8)
    target_lang: str = Field("ar", max_length=8)
    glossary_id: int | None = None
    sample_key: Literal["medical", "legal", "conference"] | None = None
    density: Density = "standard"
    save_unknown: bool = True
    use_ai: bool = True


class SessionUpdate(BaseModel):
    name: str | None = Field(None, max_length=160)
    density: Density | None = None
    save_unknown: bool | None = None
    use_ai: bool | None = None
    glossary_id: int | None = None
    source_lang: str | None = Field(None, max_length=8)
    target_lang: str | None = Field(None, max_length=8)


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    source_lang: str
    target_lang: str
    density: str
    save_unknown: bool
    use_ai: bool
    status: str
    mode: str | None
    glossary_id: int | None
    active_seconds: float


class GlossaryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: Category = "general"
    source_lang: str = Field("en", max_length=8)
    target_lang: str = Field("ar", max_length=8)
    description: str = ""


class GlossaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    source_lang: str
    target_lang: str
    description: str
    is_reusable: bool
    origin: str
    term_count: int = 0


class TermIn(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    target_equivalent: str = Field("", max_length=300)
    definition: str = Field("", max_length=200)
    long_definition: str = ""
    pronunciation: str = Field("", max_length=200)
    category: str = Field("", max_length=64)
    context: str = ""
    abbreviation: str = Field("", max_length=32)
    expansion: str = Field("", max_length=200)
    aliases: list[str] = []
    context_keywords: list[str] = []
    requires_context: bool = False
    verification: Literal["verified", "unverified", "needs_review"] = "unverified"
    source: str = Field("", max_length=200)


class TermPatch(BaseModel):
    term: str | None = Field(None, min_length=1, max_length=200)
    target_equivalent: str | None = Field(None, max_length=300)
    definition: str | None = Field(None, max_length=200)
    long_definition: str | None = None
    pronunciation: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=64)
    context: str | None = None
    abbreviation: str | None = Field(None, max_length=32)
    expansion: str | None = Field(None, max_length=200)
    aliases: list[str] | None = None
    context_keywords: list[str] | None = None
    requires_context: bool | None = None
    verification: Literal["verified", "unverified", "needs_review"] | None = None
    source: str | None = Field(None, max_length=200)


class TermOut(TermIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    glossary_id: int


class CsvImport(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)


class SheetImport(BaseModel):
    url: str = Field(min_length=10, max_length=2000)
    name: str | None = Field(None, max_length=160)
    category: Category = "general"
    glossary_id: int | None = None  # append to an existing glossary


class UnknownPatch(BaseModel):
    verified_definition: str | None = Field(None, max_length=300)
    verified_equivalent: str | None = Field(None, max_length=300)
    verified_pronunciation: str | None = Field(None, max_length=200)
    status: Literal["pending", "added", "dismissed"] | None = None


class AddToGlossary(BaseModel):
    glossary_id: int | None = None  # default: the reusable "My verified terms"
    term: str | None = Field(None, max_length=200)
    definition: str | None = Field(None, max_length=200)
    target_equivalent: str | None = Field(None, max_length=300)
    pronunciation: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=64)
