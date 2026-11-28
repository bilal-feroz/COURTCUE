"""End-to-end API and live-socket behaviour (no microphone, no paid APIs)."""

from __future__ import annotations

import pytest  # noqa: F401
from fastapi.testclient import TestClient


def until(ws, kind: str, limit: int = 20) -> dict:
    for _ in range(limit):
        m = ws.receive_json()
        if m["type"] == kind:
            return m
    raise AssertionError(f"no {kind} message")


def start_live(client, sample="medical"):
    sess = client.post(f"/api/sessions/quickstart/{sample}").json()
    ws = client.websocket_connect(f"/ws/live/{sess['id']}")
    return sess, ws


def test_health_reports_real_capabilities(client):
    h = client.get("/api/health").json()
    assert h["ok"] is True
    assert h["stt"]["provider"] == "none" and h["stt"]["available"] is False
    assert h["ai"]["available"] is False  # no key in tests


def test_samples_have_at_least_15_terms(client):
    samples = client.get("/api/samples").json()
    assert {s["key"] for s in samples} == {"medical", "legal", "conference"}
    assert all(s["term_count"] >= 15 for s in samples)


def test_full_flow_known_unknown_save_end_review(client):
    sess, ws = start_live(client)
    with ws:
        state = ws.receive_json()
        assert state["type"] == "state" and state["session"]["status"] == "ready"
        assert state["listening"] is False  # nothing is being processed yet
        ws.send_json({"type": "start", "mode": "typed"})
        assert until(ws, "status")["status"] == "live"
        ws.send_json({"type": "typed", "text": "The patient may require a cholecystectomy."})
        cue = until(ws, "cue")["cue"]
        assert cue["label"] == "GLOSSARY" and cue["equivalent"] == "استئصال المرارة"

        ws.send_json({"type": "typed", "text": "She was prescribed levetiracetam after the seizure."})
        unk = until(ws, "cue")["cue"]
        # AI is off in tests: the card must say so, never invent a definition.
        assert unk["kind"] == "unknown" and unk["label"] == "UNRECOGNISED TERM"
        assert unk["definition"] == "Possible medication (name pattern)"

        ws.send_json({"type": "typed", "text": "Court cue, save this term", "role": "self"})
        upd = until(ws, "cue_update")["cue"]
        assert upd["id"] == unk["id"] and upd["saved"] is True
        assert until(ws, "toast")["text"] == "Saved for review"

        ws.send_json({"type": "end"})
        summary = until(ws, "ended")["summary"]

    c = summary["counts"]
    assert c["terms_detected"] == 2 and c["glossary_matches"] == 1 and c["unknown_terms"] == 1 and c["saved"] == 1
    review = client.get(f"/api/review/unknown?session_id={sess['id']}").json()
    assert [r["surface"] for r in review] == ["levetiracetam"] and review[0]["saved_by_user"]


def test_pause_stops_processing(client):
    _, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "pause"})
        assert until(ws, "status")["status"] == "paused"
        ws.send_json({"type": "typed", "text": "The patient may require a cholecystectomy."})
        ws.send_json({"type": "ping", "t": 1})
        # The only reply is the pong: nothing was processed while paused.
        assert ws.receive_json()["type"] == "pong"
        ws.send_bytes(bytes([2]) + b"\x00\x10" * 1600)  # audio frames are dropped too
        ws.send_json({"type": "resume"})
        assert until(ws, "status")["status"] == "live"


def test_stt_unavailable_is_reported_not_faked(client):
    _, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "live_mic"})
        status = until(ws, "status")
        assert status["listening"] is False
        ws.send_json({"type": "mic_state", "on": True, "source": "glasses"})
        until(ws, "status")
        ws.send_bytes(bytes([2]) + b"\x00\x10" * 1600)
        msg = until(ws, "status")
        assert "turned off" in msg["message"] or "unavailable" in msg["message"].lower()
        assert msg["listening"] is False


def test_reconnect_receives_history(client):
    sess, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "typed", "text": "Start an anticoagulant."})
        until(ws, "cue")
    with client.websocket_connect(f"/ws/live/{sess['id']}") as ws2:
        state = ws2.receive_json()
        assert state["session"]["status"] == "live"
        assert [c["term"] for c in state["cues"]] == ["Anticoagulant"]


def test_review_add_to_reusable_glossary_then_matched_next_session(client):
    sess, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "typed", "text": "He takes levetiracetam daily."})
        until(ws, "cue")
        ws.send_json({"type": "end"})
        until(ws, "ended")
    unk = client.get(f"/api/review/unknown?session_id={sess['id']}").json()[0]
    client.patch(f"/api/unknown/{unk['id']}", json={"verified_definition": "Anti-seizure medicine", "verified_equivalent": "ليفيتيراسيتام"})
    added = client.post(f"/api/unknown/{unk['id']}/add-to-glossary", json={}).json()
    assert added["verification"] == "verified"

    # Next session: the term now comes from "MY TERMS", not "unknown".
    sess2, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "typed", "text": "Continue the levetiracetam."})
        cue = until(ws, "cue")["cue"]
        assert cue["label"] == "MY TERMS" and cue["definition"] == "Anti-seizure medicine"


def test_delete_session_removes_its_data(client):
    sess, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "typed", "text": "levetiracetam"})
        until(ws, "cue")
        ws.send_json({"type": "end"})
        until(ws, "ended")
    assert client.delete(f"/api/sessions/{sess['id']}").status_code == 204
    assert client.get(f"/api/sessions/{sess['id']}").status_code == 404
    assert client.get(f"/api/review/unknown?session_id={sess['id']}").json() == []


def test_csv_import_and_export_roundtrip(client):
    g = client.post("/api/glossaries", json={"name": "Renal", "category": "medical"}).json()
    csv_text = "term,target_equivalent,definition,abbreviation,aliases\nEstimated glomerular filtration rate,معدل الترشيح الكبيبي المقدر,Kidney filtering rate,eGFR,glomerular filtration rate\n"
    r = client.post(f"/api/glossaries/{g['id']}/import", json={"csv": csv_text}).json()
    assert r["imported"] == 1
    out = client.get(f"/api/glossaries/{g['id']}/export.csv").text
    assert "eGFR" in out and "glomerular filtration rate" in out
    bad = client.post(f"/api/glossaries/{g['id']}/import", json={"csv": "name\nx\n"})
    assert bad.status_code == 422


def test_sheet_import_rejects_non_google_urls(client):
    r = client.post("/api/glossaries/import-sheet", json={"url": "https://example.com/terms.csv"})
    assert r.status_code == 422


def test_unknown_session_socket_closes_cleanly(client):
    with client.websocket_connect("/ws/live/9999") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error" and msg["fatal"]


def test_ai_corrected_spelling_reaches_review_and_glossary(client, monkeypatch):
    from courtcue.ai.base import Explanation
    from courtcue.live import runtime

    class FakeClaude:
        name = "claude"
        available = True

        async def explain(self, query):
            return Explanation(known=True, term="levetiracetam", definition="Anti-seizure medicine",
                               target_equivalent="ليفيتيراسيتام", confidence=0.96, model="fake")

    monkeypatch.setattr(runtime, "make_explainer", lambda: FakeClaude())
    sess, ws = start_live(client)
    with ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        until(ws, "status")
        ws.send_json({"type": "typed", "text": "He was prescribed levitiracetam after the seizure."})
        assert until(ws, "cue")["cue"]["kind"] == "pending"
        upd = until(ws, "cue_update")["cue"]
        assert upd["kind"] == "ai" and upd["term"] == "levetiracetam" and upd["heard"] == "levitiracetam"
        ws.send_json({"type": "end"})
        summary = until(ws, "ended")["summary"]
    assert [d["term"] for d in summary["unknown"]] == ["levetiracetam"]
    unk = client.get(f"/api/review/unknown?session_id={sess['id']}").json()[0]
    assert unk["surface"] == "levitiracetam" and unk["ai_term"] == "levetiracetam"
    added = client.post(f"/api/unknown/{unk['id']}/add-to-glossary", json={"term": unk["ai_term"]}).json()
    assert added["verification"] == "needs_review"  # AI draft, not yet confirmed by the interpreter
