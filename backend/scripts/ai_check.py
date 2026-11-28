"""Live check of the Claude unknown-term explainer.

Sends the out-of-glossary terms from the demo scenarios (one sentence each)
and prints what the lens would show, the confidence and the latency. Needs
ANTHROPIC_API_KEY in backend/.env; each run costs a fraction of a cent.

    python scripts/ai_check.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from courtcue.ai import TermQuery, make_explainer  # noqa: E402
from courtcue.config import settings  # noqa: E402

CASES = [
    ("levetiracetam", "Your neurologist also prescribed levetiracetam following the seizure last year.", "medical", "medication"),
    ("prima facie", "In any event, there is a prima facie case that the defendant acted in bad faith.", "legal", "legal term (Latin)"),
    ("OPC", "We also run large language models at the edge, using the OPC UA standard for interoperability.", "conference", "abbreviation"),
    ("apixaban", "She takes apixaban twice daily for her atrial fibrillation.", "medical", "medication"),
    # A made-up word: the right answer is "not known", never a definition.
    ("zentraxolib", "The patient was started on zentraxolib last month.", "medical", "medication"),
]


async def main() -> int:
    explainer = make_explainer()
    if not explainer.available:
        print("AI unavailable: set ANTHROPIC_API_KEY in backend/.env")
        return 1
    print(f"model={settings.claude_model} effort={settings.claude_effort} thinking={settings.claude_thinking}\n")
    failures = 0
    for surface, sentence, domain, guess in CASES:
        exp = await explainer.explain(TermQuery(surface, sentence, domain, "en", "ar", guess))
        if exp is None:
            print(f"{surface:14} → no answer (error or timeout)")
            failures += 1
            continue
        shown = exp.known and exp.confidence >= 0.6 and bool(exp.definition)
        lens = f"{exp.definition} | {exp.target_equivalent} | say {exp.pronunciation}" if shown else "UNRECOGNISED TERM"
        print(f"{surface:14} → {lens}")
        print(f"{'':16}known={exp.known} conf={exp.confidence:.2f} {exp.latency_ms} ms  model={exp.model}")
        if exp.caution:
            print(f"{'':16}caution: {exp.caution}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
