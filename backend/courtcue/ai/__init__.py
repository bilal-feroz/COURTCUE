"""AI fallback for unknown terms (provider-neutral)."""

from __future__ import annotations

from ..config import settings
from .base import Explanation, NullExplainer, TermExplainer, TermQuery

__all__ = ["Explanation", "NullExplainer", "TermExplainer", "TermQuery", "make_explainer"]


def make_explainer() -> TermExplainer:
    if not settings.ai_available:
        return NullExplainer()
    from .claude import ClaudeExplainer

    return ClaudeExplainer(
        api_key=settings.anthropic_api_key,
        model=settings.claude_model,
        effort=settings.claude_effort,
        timeout_s=settings.ai_timeout_s,
        thinking=settings.claude_thinking,
    )
