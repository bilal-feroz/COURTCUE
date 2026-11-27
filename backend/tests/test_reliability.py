"""Reliability and privacy guarantees from the brief."""

from __future__ import annotations

import time

from sqlalchemy import inspect

from courtcue.db import Base


def test_schema_has_no_audio_or_transcript_storage():
    from courtcue import models  # noqa: F401

    columns = {c.name for t in Base.metadata.tables.values() for c in t.columns}
    tables = set(Base.metadata.tables)
    assert not {"transcripts", "audio", "recordings"} & tables
    assert not {c for c in columns if any(k in c for k in ("audio", "pcm", "transcript", "wav"))}


def test_session_ending_unexpectedly_is_marked_interrupted(client, monkeypatch):
    from courtcue.live import runtime

    monkeypatch.setattr(runtime, "RECONNECT_GRACE_S", 0.2)
    sess = client.post("/api/sessions/quickstart/medical").json()
    with client.websocket_connect(f"/ws/live/{sess['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "start", "mode": "typed"})
        assert ws.receive_json()["type"] == "status"
    # The glasses vanished (socket closed, no reconnect within the grace period).
    deadline = time.time() + 5
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/sessions/{sess['id']}").json()["status"]
        if status == "interrupted":
            break
        time.sleep(0.1)
    assert status == "interrupted"
    summary = client.get(f"/api/sessions/{sess['id']}/summary").json()
    assert summary["status"] == "interrupted"


def test_tables_created(client):
    from courtcue import db

    assert {"sessions", "detected_terms", "unknown_terms"} <= set(inspect(db.engine).get_table_names())
