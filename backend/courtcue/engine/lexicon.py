"""Small built-in word lists the engine relies on.

These are deliberately compact and hand-written. They are heuristics for
*spotting* candidate terms, never sources of definitions.
"""

from __future__ import annotations

import re

# Function words and very common words. A fuzzy window made only of these is
# never treated as a term, and they never start an unknown-term candidate.
STOPWORDS: frozenset[str] = frozenset(
    """
    a an the and or but if then else so of to in on at by for with from into onto over under about above below
    after before during since until while as than that this these those there here where when why how what which
    who whom whose is am are was were be been being have has had do does did done can could will would shall should
    may might must not no nor yes it its it's i me my mine we us our ours you your yours he him his she her hers they
    them their theirs one two three four five six seven eight nine ten first second next last also just only very
    really quite more most less least much many some any all each every both either neither few other another such
    own same too again further once now still already ever never always often sometimes up down out off away back
    well good bad new old right left get got make made take took give gave go went come came see saw know knew think
    thought say said tell told ask asked need needs needed want wanted like look looks use used work works try tried
    let lets okay ok yeah mr mrs ms dr doctor sir madam please thank thanks today tomorrow yesterday week weeks month
    months year years day days time times morning evening night monday tuesday wednesday thursday friday saturday
    sunday patient patients court judge your honour honor
    """.split()
)

# Acronyms that are ordinary vocabulary in the settings COURTCUE targets and
# would only add noise if flagged as unknown.
COMMON_ACRONYMS: frozenset[str] = frozenset(
    "ok tv us uk uae usa eu un am pm id ceo cfo cto vip faq pdf ai it hr pr ok gps".split()
)

DIGIT_WORDS: dict[str, str] = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
}

# Morphology that strongly suggests clinical vocabulary.
MEDICAL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p), label)
    for p, label in [
        (r".{3,}(ectomy|otomy|ostomy|plasty|scopy|graphy|gram)$", "procedure or test"),
        (r".{3,}(itis|osis|emia|aemia|penia|algia|pathy|megaly|plegia|trophy|cytosis|oma)$", "condition"),
        (
            r".{3,}(mab|tinib|nib|pril|sartan|olol|statin|azole|cillin|mycin|cycline|floxacin|vir|prazole|tidine"
            r"|dipine|parin|xaban|gatran|racetam|triptan|setron|barbital|azepam|zolam|oxetine|afil|lukast|gliptin"
            r"|gliflozin|glutide|semide|thiazide|profen|codone|morphine|caine|lamide|trigine|zepine|apine|idone)$",
            "medication",
        ),
    ]
)

# Latin and law-French phrases common in common-law proceedings.
LEGAL_PHRASES: tuple[str, ...] = (
    "prima facie", "habeas corpus", "mens rea", "actus reus", "res judicata", "sub judice", "amicus curiae",
    "inter alia", "ultra vires", "pro bono", "de facto", "de jure", "bona fide", "ex parte", "in camera",
    "voir dire", "stare decisis", "obiter dictum", "ratio decidendi", "certiorari", "mandamus",
    "subpoena duces tecum", "nolle prosequi", "forum non conveniens", "lis pendens", "force majeure",
    "pacta sunt servanda", "quantum meruit", "caveat emptor", "sui generis", "in absentia", "per curiam",
    "pro rata", "ab initio", "ex gratia", "in limine", "locus standi", "res ipsa loquitur", "sine die",
    "inter vivos", "mutatis mutandis", "nemo judex", "audi alteram partem", "estoppel", "laches",
)

# Words that signal the session domain; used to bias unknown-term guesses.
DOMAIN_HINTS: dict[str, frozenset[str]] = {
    "medical": frozenset("dose mg tablet prescribed scan surgery symptoms diagnosis blood clinic ward".split()),
    "legal": frozenset("court counsel claim contract witness hearing ruling evidence tribunal clause".split()),
    "conference": frozenset("energy grid capacity investment platform data infrastructure deployment".split()),
}
