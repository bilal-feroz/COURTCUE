"""Claude explainer: parsing, refusals and failure handling, with a fake client."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import anthropic

from courtcue.ai import NullExplainer, TermQuery
from courtcue.ai.claude import ClaudeExplainer

QUERY = TermQuery("levetiracetam", "The patient was prescribed levetiracetam after the seizure.", "medical")


def _response(payload: dict | None = None, stop_reason: str = "end_turn"):
    content = [] if payload is None else [SimpleNamespace(type="text", text=json.dumps(payload))]
    return SimpleNamespace(stop_reason=stop_reason, content=content, model="claude-opus-5-5")


def _error(cls, message="boom"):
    err = cls.__new__(cls)
    err.message = message
    err.status_code = 400
    return err


class FakeMessages:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    async def create(self, **kw):
        self.calls.append(kw)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make(plain=(), beta=()):
    ex = ClaudeExplainer(api_key="test-key", model="claude-opus-5-5")
    plain_m, beta_m = FakeMessages(plain), FakeMessages(beta)
    ex._client = SimpleNamespace(messages=plain_m, beta=SimpleNamespace(messages=beta_m))
    return ex, plain_m, beta_m


KNOWN = {
    "known": True, "term": "Levetiracetam", "category": "medication",
    "definition": "Anti-seizure medicine", "detail": "An antiepileptic drug.",
    "target_equivalent": "ليفيتيراسيتام", "pronunciation": "lee-vuh-ty-RAS-uh-tam",
    "confidence": 0.93, "caution": "",
}


def test_known_term_parsed_and_only_sentence_sent():
    ex, _, beta = make(beta=[_response(KNOWN)])
    out = asyncio.run(ex.explain(QUERY))
    assert out.known and out.definition == "Anti-seizure medicine" and out.confidence == 0.93
    sent = beta.calls[0]["messages"][0]["content"]
    assert "levetiracetam after the seizure" in sent
    assert beta.calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert beta.calls[0]["fallbacks"] == "default"


def test_unknown_answer_is_preserved():
    ex, _, _ = make(beta=[_response({**KNOWN, "known": False, "definition": ""})])
    assert asyncio.run(ex.explain(QUERY)).known is False


def test_refusal_becomes_not_known():
    ex, _, _ = make(beta=[_response(None, stop_reason="refusal")])
    out = asyncio.run(ex.explain(QUERY))
    assert out is not None and out.known is False


def test_timeout_returns_none():
    ex, _, _ = make(beta=[_error(anthropic.APITimeoutError)])
    assert asyncio.run(ex.explain(QUERY)) is None


def test_fallbacks_rejected_then_plain_endpoint_used():
    ex, plain, _ = make(plain=[_response(KNOWN), _response(KNOWN)], beta=[_error(anthropic.BadRequestError)])
    assert asyncio.run(ex.explain(QUERY)).known
    assert asyncio.run(ex.explain(QUERY)).known
    assert len(plain.calls) == 2 and "fallbacks" not in plain.calls[0]


def test_non_json_output_returns_none():
    ex, _, _ = make(beta=[SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="hi")], model="m")])
    assert asyncio.run(ex.explain(QUERY)) is None


def test_null_explainer_never_invents():
    n = NullExplainer()
    assert not n.available and asyncio.run(n.explain(QUERY)) is None


def test_lens_equivalent_keeps_one_short_rendering():
    from courtcue.ai.claude import _lens_equivalent

    assert _lens_equivalent("دعوى ظاهرة الصحة / قرينة ظاهرة (يُقال أيضاً)") == "دعوى ظاهرة الصحة"
    assert _lens_equivalent("أو بي سي يو إيه (OPC UA)، المعيار الموحد") == "أو بي سي يو إيه"
    assert _lens_equivalent("ليفيتيراسيتام") == "ليفيتيراسيتام"


def test_thinking_off_only_on_sonnet_5_5_and_without_fallbacks():
    ex = ClaudeExplainer(api_key="k", model="claude-sonnet-5-5", thinking="off")
    plain = FakeMessages([_response(KNOWN)])
    ex._client = SimpleNamespace(messages=plain, beta=SimpleNamespace(messages=FakeMessages([])))
    asyncio.run(ex.explain(QUERY))
    assert plain.calls[0]["thinking"] == {"type": "between_tools"}
    assert "fallbacks" not in plain.calls[0]
    other = ClaudeExplainer(api_key="k", model="claude-opus-5-5", thinking="off")
    assert other.thinking_off is False
