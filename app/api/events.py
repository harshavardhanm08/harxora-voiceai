"""WebSocket event shapes.

Client -> server: join_room, request_turn, start_speaking, binary audio
frames, stop_speaking, playback_completed, cancel_turn, leave_room.
Server -> client: room_joined, participant_joined, participant_left,
turn_granted, turn_denied, turn_state, turn_completed, message_sent,
translation_ready, room_closed, error.

Close codes: 1000 left, 4000 replaced by another tab, 4401 bad or
expired token, 4403 not in this room, 4410 room closed, 4429 rate limited.
"""

from pydantic import BaseModel, Field

CLIENT_EVENTS = {
    "join_room",
    "request_turn",
    "start_speaking",
    "stop_speaking",
    "playback_completed",
    "cancel_turn",
    "leave_room",
}

MAX_WS_TEXT_BYTES = 4096
MAX_WS_BINARY_BYTES = 64 * 1024


class ClientEvent(BaseModel):
    type: str = Field(max_length=40)
    message_id: str | None = Field(default=None, max_length=64)


def error_event(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}
