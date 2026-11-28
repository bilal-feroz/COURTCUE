"""Explain unknown terms with Claude (Anthropic Messages API).

What is sent: the unknown span, the one sentence it was heard in, the session
category and the language pair. Nothing else from the conversation.

What comes back is forced into a JSON schema and always displayed as
"AI · unverified". The prompt tells the model to answer `known: false` rather
than guess, and the runtime drops anything below a confidence floor.
"""

from __future__ import annotations

import json
import logging
import time

import anthropic

from .base import Explanation, TermQuery

log = logging.getLogger("courtcue.ai")

LANG_NAMES = {"en": "English", "ar": "Arabic", "ur": "Urdu", "hi": "Hindi", "fr": "French", "es": "Spanish"}

SYSTEM_PROMPT = """You are a terminology reference for professional interpreters working live.
An interpreter just heard a word or phrase that is not in their prepared glossary. Identify it so they
can keep interpreting.

Rules:
- Only describe terms you can identify with high confidence as established vocabulary (a real drug,
  procedure, legal doctrine, organisation, technology, standard, etc.). If you are not sure what it is,
  or it may be a misrecognised or invented word, return known=false and leave the other fields empty.
- definition: at most 8 plain words, readable at a glance. No dosages, no advice, no diagnosis.
- detail: one or two short factual sentences. Mention alternative target-language renderings here.
- target_equivalent: the ONE term interpreters most commonly use in the target language, at most four
  words, no alternatives, slashes or parentheses (it is shown on a tiny display). If the term is usually
  kept or transliterated, give that form. If you do not know an established equivalent, leave it empty.
  Never present an unofficial rendering as an official or legally authoritative translation.
- pronunciation: simple English respelling with the stressed syllable in capitals.
- confidence: your probability (0 to 1) that the identification and definition are correct.
- caution: a few words if the interpreter should verify something (e.g. "Brand names vary by country"),
  otherwise empty."""

SCHEMA = {
    "type": "object",
    "properties": {
        "known": {"type": "boolean"},
        "term": {"type": "string"},
        "category": {"type": "string"},
        "definition": {"type": "string"},
        "detail": {"type": "string"},
        "target_equivalent": {"type": "string"},
        "pronunciation": {"type": "string"},
        "confidence": {"type": "number"},
        "caution": {"type": "string"},
    },
    "required": [
        "known", "term", "category", "definition", "detail",
        "target_equivalent", "pronunciation", "confidence", "caution",
    ],
    "additionalProperties": False,
}

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeExplainer:
    name = "claude"

    def __init__(
        self, api_key: str, model: str, effort: str = "low", timeout_s: float = 8.0, thinking: str = "adaptive"
    ):
        self.model = model
        self.effort = effort
        self.timeout_s = timeout_s
        # Thinking off is a Sonnet 5.5 option ("between_tools"); other models
        # reject it, so it is only sent there.
        self.thinking_off = thinking == "off" and model.startswith("claude-sonnet-5-5")
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_s, max_retries=1) if api_key else None
        # Server-side fallbacks re-run the same request on another model, which
        # would not accept between_tools, so they are only used with thinking on.
        self._use_fallbacks = not self.thinking_off

    @property
    def available(self) -> bool:
        return self._client is not None

    def _user_message(self, q: TermQuery) -> str:
        return (
            f"Session type: {q.domain}\n"
            f"Source language: {LANG_NAMES.get(q.source_lang, q.source_lang)}\n"
            f"Target language: {LANG_NAMES.get(q.target_lang, q.target_lang)}\n"
            f"Pattern hint (heuristic, may be wrong): {q.guessed_category or 'none'}\n"
            f"Sentence heard: \"{q.sentence.strip()}\"\n"
            f"Unknown term: \"{q.surface.strip()}\""
        )

    async def explain(self, query: TermQuery) -> Explanation | None:
        if not self._client:
            return None
        started = time.perf_counter()
        params = dict(
            model=self.model,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": self._user_message(query)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
        )
        if self.thinking_off:
            params["thinking"] = {"type": "between_tools"}
        try:
            if self._use_fallbacks:
                try:
                    response = await self._client.beta.messages.create(
                        **params, betas=[FALLBACK_BETA], fallbacks="default"
                    )
                except anthropic.BadRequestError as e:
                    # Server-side fallbacks are not available on every platform or
                    # model; remember that and use the plain endpoint from now on.
                    log.warning("Claude fallbacks unavailable (%s); retrying without", e.message)
                    self._use_fallbacks = False
                    response = await self._client.messages.create(**params)
            else:
                response = await self._client.messages.create(**params)
        except anthropic.RateLimitError:
            log.warning("Claude rate limited; skipping explanation")
            return None
        except anthropic.APITimeoutError:
            log.warning("Claude timed out after %.1fs", self.timeout_s)
            return None
        except anthropic.APIConnectionError as e:
            log.warning("Claude unreachable: %s", e)
            return None
        except anthropic.APIStatusError as e:
            log.error("Claude API error %s: %s", e.status_code, e.message)
            return None

        latency = int((time.perf_counter() - started) * 1000)
        if response.stop_reason == "refusal":
            log.info("Claude declined to explain %r", query.surface)
            return Explanation(known=False, model=response.model, latency_ms=latency)
        text = next((b.text for b in response.content if getattr(b, "type", "") == "text"), "")
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            log.error("Claude returned non-JSON output")
            return None
        return Explanation(
            known=bool(data.get("known")),
            term=str(data.get("term", "")).strip(),
            category=str(data.get("category", "")).strip(),
            definition=str(data.get("definition", "")).strip(),
            detail=str(data.get("detail", "")).strip(),
            target_equivalent=_lens_equivalent(str(data.get("target_equivalent", ""))),
            pronunciation=str(data.get("pronunciation", "")).strip(),
            confidence=_clamp(data.get("confidence", 0.0)),
            caution=str(data.get("caution", "")).strip(),
            model=response.model,
            latency_ms=latency,
        )


def _lens_equivalent(text: str) -> str:
    """Keep only the first rendering: the lens has room for one short phrase."""
    text = text.strip()
    for sep in (" / ", "/", "(", "،", ";", ",", " or ", " أو "):
        if sep in text:
            head = text.split(sep, 1)[0].strip()
            if head:
                text = head
    return text[:60]


def _clamp(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0
