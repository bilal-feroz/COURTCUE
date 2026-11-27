"""Terminology engine behaviour, one test per scenario in the product brief."""

from __future__ import annotations

import pytest

from courtcue.engine import MatchType, TermEntry, TerminologyEngine, TermSource, Utterance
from courtcue.samples import entries_from_sample


def make(domain: str = "medical", **kw) -> TerminologyEngine:
    return TerminologyEngine(entries_from_sample(domain), domain, **kw)


def say(engine: TerminologyEngine, text: str, t: float = 0.0, **kw):
    return engine.process(Utterance(text, start_s=t, end_s=t + 2, **kw))


def shown(result) -> list[str]:
    return [h.entry.term for h in result.hits]


# 1. Known term in glossary -------------------------------------------------

def test_known_term_is_shown_with_equivalent_and_definition():
    r = say(make(), "The patient may require a cholecystectomy.")
    assert shown(r) == ["Cholecystectomy"]
    hit = r.hits[0]
    assert hit.match_type == MatchType.EXACT
    assert hit.entry.target_equivalent == "استئصال المرارة"
    assert hit.entry.definition == "Gallbladder removal surgery"
    assert hit.confidence > 0.9 and not hit.uncertain


def test_longest_phrase_wins():
    r = say(make(), "There is a risk of deep vein thrombosis after the flight.")
    assert shown(r) == ["Deep vein thrombosis"]


def test_legal_and_conference_examples_from_brief():
    assert shown(say(make("legal"), "The defendant has requested an injunction.")) == ["Defendant", "Injunction"]
    assert shown(say(make("conference"), "We are deploying a digital twin.")) == ["Digital twin"]


def test_ordinary_sentence_triggers_nothing():
    r = say(make(), "Good morning, how are you feeling today? Please take a seat.")
    assert r.hits == [] and r.unknowns == []


# 2. Unknown technical term -------------------------------------------------

def test_unknown_medication_is_flagged_with_reason_not_definition():
    r = say(make(), "The patient was prescribed levetiracetam following the seizure.")
    assert r.hits == []
    assert len(r.unknowns) == 1
    u = r.unknowns[0]
    assert u.surface == "levetiracetam"
    assert u.guessed_category == "medication"
    assert "racetam" in u.reason


def test_unknown_legal_latin_phrase():
    r = say(make("legal"), "Counsel says there is a prima facie case here.")
    assert [u.surface for u in r.unknowns] == ["prima facie"]


def test_unknown_acronym_in_conference():
    r = say(make("conference"), "Our NOC monitors every substation.")
    assert [u.surface for u in r.unknowns] == ["NOC"]
    assert r.unknowns[0].guessed_category == "abbreviation"


def test_person_named_with_honorific_is_not_terminology():
    r = say(make(), "Good morning, I am Dr. Haddad and this is Mr. Rahman.")
    assert r.unknowns == []


# 3. Same term repeated -----------------------------------------------------

def test_repeated_term_is_suppressed_then_returns_after_cooldown():
    e = make(cooldown_s=45)
    assert shown(say(e, "We will start an anticoagulant.", t=0)) == ["Anticoagulant"]
    r = say(e, "Pause the anticoagulant before surgery.", t=20)
    assert r.hits == [] and shown_suppressed(r) == ["Anticoagulant"]
    assert shown(say(e, "Restart the anticoagulant afterwards.", t=80)) == ["Anticoagulant"]


def test_term_twice_in_one_sentence_shows_once():
    r = say(make(), "An anticoagulant, yes, an anticoagulant.")
    assert shown(r) == ["Anticoagulant"] and r.suppressed == []


def test_release_lets_interpreter_recall_a_suppressed_term():
    e = make()
    first = say(e, "Start an anticoagulant.", t=0).hits[0]
    e.release(first.entry.id)
    assert shown(say(e, "The anticoagulant is important.", t=5)) == ["Anticoagulant"]


def shown_suppressed(result) -> list[str]:
    return [h.entry.term for h in result.suppressed]


# 4. Similar terms with different meanings -----------------------------------

def test_discharge_hospital_vs_fluid_sense():
    e = make()
    home = say(e, "Discharge should be possible on Thursday and you can go home.", t=0).hits[0]
    assert home.entry.target_equivalent == "الخروج من المستشفى"
    fluid = say(e, "Is there any discharge from the wound?", t=10).hits[0]
    assert fluid.entry.target_equivalent == "إفرازات"
    assert fluid.alternatives  # the other sense is available for "clarify"


def test_common_word_with_technical_sense_needs_context():
    legal = make("legal")
    assert say(legal, "Thank you for your consideration.").hits == []
    r = say(legal, "Without consideration the contract is not binding.", t=60)
    assert shown(r) == ["Consideration"]


def test_plant_only_in_energy_sense():
    conf = make("conference")
    assert say(conf, "There is a plant in the lobby.").hits == []
    assert shown(say(conf, "The new solar plant adds 2 gigawatt of capacity.", t=60)) == ["Plant"]


def test_ambiguous_sense_is_marked_uncertain():
    e = make()
    r = say(e, "Discharge from the ward will depend on the wound.")
    assert r.hits and r.hits[0].uncertain


# 5. Abbreviation expansion -------------------------------------------------

@pytest.mark.parametrize(
    "text",
    ["Your HbA1c is 8.1 percent.", "Your H B A one C is high.", "His Hb A1c came back.", "The hemoglobin A1c result."],
)
def test_hba1c_variants(text):
    r = say(make(), text)
    assert shown(r) == ["HbA1c"]
    assert r.hits[0].entry.expansion == "glycated haemoglobin"


def test_two_letter_abbreviation_needs_capitals_or_spelling():
    e = make()
    assert shown(say(e, "She had an MI on Tuesday.")) == ["Myocardial infarction"]
    assert say(e, "Tell me about mi casa.", t=60).hits == []


def test_alias_abbreviation_ekg():
    assert shown(say(make(), "The EKG looks normal.")) == ["Electrocardiogram"]


# 6. Incorrect speech recognition -------------------------------------------

@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        ("we recommend a cola cystectomy", "Cholecystectomy"),
        ("signs of thrombo cytopenia", "Thrombocytopenia"),
        ("start an anti-coagulant", "Anticoagulant"),
        ("history of hyper tension", "Hypertension"),
    ],
)
def test_misrecognised_terms_are_repaired(heard, expected):
    r = say(make(), heard)
    assert shown(r) == [expected]


def test_fuzzy_repair_is_flagged_uncertain_when_not_exact():
    hit = say(make(), "we recommend a cola cystectomy").hits[0]
    assert hit.match_type == MatchType.FUZZY
    assert hit.uncertain


# 7. Low-confidence detection -----------------------------------------------

def test_low_recogniser_confidence_is_logged_not_shown():
    r = say(make(), "There is thrombocytopenia.", confidence=0.1)
    assert r.hits == [] and [h.entry.term for h in r.low_confidence] == ["Thrombocytopenia"]


def test_middling_confidence_is_shown_with_uncertainty():
    r = say(make(), "There is thrombocytopenia.", confidence=0.5)
    assert shown(r) == ["Thrombocytopenia"] and r.hits[0].uncertain


# 8. Different source languages ---------------------------------------------

def test_arabic_source_glossary_with_diacritics_and_alef_variants():
    entries = [
        TermEntry(1, "احتشاء عضلة القلب", target_equivalent="Myocardial infarction", definition="Heart attack", domain="medical"),
        TermEntry(2, "أمر قضائي", target_equivalent="Injunction", definition="Court order", domain="legal"),
    ]
    e = TerminologyEngine(entries, "medical")
    r = e.process(Utterance("المريض أصيب باحتشاءِ عضلةِ القلبِ", language="ar"))
    # "باحتشاء" carries an attached preposition; the fuzzy pass reconciles it.
    assert [h.entry.target_equivalent for h in r.hits] == ["Myocardial infarction"]
    r2 = e.process(Utterance("صدر امر قضائي", language="ar", start_s=60, end_s=62))
    assert [h.entry.target_equivalent for h in r2.hits] == ["Injunction"]


# Glossary priority and edge cases ------------------------------------------

def test_session_glossary_outranks_reusable_glossary():
    session = TermEntry(1, "Stent", definition="session sense", domain="medical")
    reusable = TermEntry(2, "Stent", definition="my old note", domain="medical", origin=TermSource.REUSABLE_GLOSSARY)
    r = TerminologyEngine([reusable, session], "medical").process(Utterance("A stent was placed."))
    assert r.hits[0].entry.definition == "session sense"


def test_empty_glossary_still_detects_unknowns():
    e = TerminologyEngine([], "medical")
    r = e.process(Utterance("She takes apixaban twice daily."))
    assert r.hits == [] and [u.surface for u in r.unknowns] == ["apixaban"]


def test_empty_utterance():
    r = make().process(Utterance("   "))
    assert r.hits == [] and r.unknowns == []
