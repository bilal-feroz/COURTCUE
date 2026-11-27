"""WebSocket endpoint for a live session.

Binary frames: 1 byte speaker role (0 unknown, 1 self, 2 other) + PCM s16le
16 kHz mono, as received from the G2 microphone.
Text frames: JSON control messages (start, pause, resume, end, command,
mic_state, ping). See courtcue.live.runtime.LiveSession.handle_text.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..live.runtime import get_runtime

log = logging.getLogger("courtcue.ws")
router = APIRouter()


@router.websocket("/ws/live/{session_id}")
async def live(ws: WebSocket, session_id: int):
    await ws.accept()
    try:
        rt = get_runtime(session_id)
    except KeyError:
        await ws.send_text(json.dumps({"type": "error", "message": "Session not found", "fatal": True}))
        await ws.close(code=4004)
        return
    await rt.attach(ws)
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                await rt.handle_audio(msg["bytes"])
            elif msg.get("text") is not None:
                await rt.handle_text(ws, msg["text"])
    except WebSocketDisconnect:
        pass
    except Exception:  # never let one bad frame kill the server
        log.exception("live socket error (session %s)", session_id)
    finally:
        await rt.detach(ws)
