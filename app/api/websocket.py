import asyncio
import json
import logging

import anyio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.api.events import MAX_WS_BINARY_BYTES, MAX_WS_TEXT_BYTES, error_event
from app.api.rooms import find_room
from app.core.connections import manager
from app.core.rate_limit import LIMITS, limiter
from app.core.security import TokenError, verify_token
from app.core.turn_manager import TurnError, turns
from app.db.models import Participant
from app.db.session import SessionLocal
from app.services.pipeline import process_utterance

logger = logging.getLogger("app.websocket")
router = APIRouter()


def _on_turn_change(room_id, snapshot, reason, message_id):
    async def notify():
        if snapshot is None:
            await manager.broadcast(room_id, {
                "type": "turn_completed",
                "message_id": message_id,
                "reason": reason or "released",
            })
        else:
            await manager.broadcast(room_id, {"type": "turn_state", "turn": snapshot})

    try:
        asyncio.get_running_loop().create_task(notify())
    except RuntimeError:
        pass


turns.on_change = _on_turn_change


@router.websocket("/ws/rooms/{room_ref}")
async def room_socket(websocket: WebSocket, room_ref: str):
    # Accept first so the browser can see our close code instead of 1006.
    await websocket.accept()
    ip = websocket.client.host if websocket.client else "unknown"
    limit, window = LIMITS["websocket"]
    if not limiter.allow(f"websocket:{ip}", limit, window):
        await websocket.close(code=4429)
        return
    token = websocket.query_params.get("token", "")
    try:
        payload = verify_token(token)
    except TokenError:
        await websocket.close(code=4401)
        return

    async with SessionLocal() as session:
        room = await find_room(session, room_ref)
        if room is None or room.id != payload["rid"]:
            await websocket.close(code=4403)
            return
        if room.status != "open":
            await websocket.close(code=4410)
            return
        participant = await session.get(Participant, payload["pid"])
        if participant is None or participant.room_id != room.id:
            await websocket.close(code=4403)
            return
        result = await session.execute(
            select(Participant).where(Participant.room_id == room.id)
        )
        people = [
            {
                "id": p.id,
                "display_name": p.display_name,
                "spoken_language": p.spoken_language,
            }
            for p in result.scalars()
        ]
        room_id, participant_id = room.id, participant.id
        room_code = room.room_code

    # Snapshot before registering, so participant_joined can never reach
    # the other person before this person's room_joined.
    online = manager.online_ids(room_id) | {participant_id}
    for person in people:
        person["online"] = person["id"] in online
    joined_event = {
        "type": "room_joined",
        "room": {"id": room_id, "room_code": room_code, "status": "open"},
        "you": participant_id,
        "participants": people,
        "turn": turns.snapshot(room_id),
    }
    replaced = manager.add(room_id, participant_id, websocket)
    if replaced is not None and replaced is not websocket:
        try:
            await replaced.close(code=4000)
        except Exception:
            pass
    await websocket.send_json(joined_event)
    me = next(p for p in people if p["id"] == participant_id)
    await manager.broadcast(
        room_id, {"type": "participant_joined", "participant": me},
        exclude=participant_id,
    )

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data is not None:
                if len(data) > MAX_WS_BINARY_BYTES:
                    await websocket.send_json(
                        error_event("audio_too_long", "Audio frame too large."))
                    continue
                try:
                    turns.add_audio(room_id, participant_id, data)
                except TurnError as exc:
                    await websocket.send_json(error_event(exc.code, str(exc)))
                continue
            text = message.get("text") or ""
            if len(text.encode()) > MAX_WS_TEXT_BYTES:
                await websocket.send_json(
                    error_event("message_too_large", "Message too large."))
                continue
            try:
                event = json.loads(text)
                event_type = str(event.get("type", ""))[:40]
            except (ValueError, AttributeError):
                await websocket.send_json(error_event("bad_event", "Invalid message."))
                continue
            await _handle_event(
                websocket, room_id, participant_id, event_type, event
            )
            if event_type == "leave_room":
                break
    except WebSocketDisconnect:
        pass
    finally:
        # Shield cleanup: test clients cancel the server task on close and
        # would otherwise cut this short.
        with anyio.CancelScope(shield=True):
            if manager.remove(room_id, participant_id, websocket):
                turns.participant_left(room_id, participant_id)
                await manager.broadcast(room_id, {
                    "type": "participant_left",
                    "participant_id": participant_id,
                })


async def _handle_event(websocket, room_id, participant_id, event_type, event):
    try:
        if event_type == "join_room":
            return  # already joined on connect; harmless repeat
        if event_type == "request_turn":
            turn = turns.request(room_id, participant_id)
            await websocket.send_json(
                {"type": "turn_granted", "message_id": turn.message_id})
        elif event_type == "start_speaking":
            turns.start(room_id, participant_id)
        elif event_type == "stop_speaking":
            message_id, audio = turns.stop(room_id, participant_id)
            asyncio.create_task(
                process_utterance(room_id, participant_id, message_id, audio))
        elif event_type == "cancel_turn":
            turns.cancel(room_id, participant_id)
        elif event_type == "playback_completed":
            turns.playback_completed(
                room_id, participant_id, str(event.get("message_id") or ""))
        elif event_type == "leave_room":
            turns.participant_left(room_id, participant_id)
            await websocket.close(code=1000)
        else:
            await websocket.send_json(error_event("bad_event", "Unknown event."))
    except TurnError as exc:
        if event_type == "request_turn":
            await websocket.send_json(
                {"type": "turn_denied", "code": exc.code, "message": str(exc)})
        else:
            await websocket.send_json(error_event(exc.code, str(exc)))
