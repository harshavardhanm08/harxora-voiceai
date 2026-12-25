import asyncio
import logging
import uuid

logger = logging.getLogger("app.turns")

MAX_AUDIO_BYTES = 16000 * 2 * 30  # 30 s of 16 kHz mono 16-bit PCM

DEFAULT_TIMEOUTS = {
    "granted": 10,
    "recording": 35,
    "processing": 30,
    "delivering": 15,
    "waiting_for_playback": 45,
}


class TurnError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Turn:
    def __init__(self, room_id: str, owner_id: str):
        self.room_id = room_id
        self.owner_id = owner_id
        self.message_id = str(uuid.uuid4())
        self.state = "granted"
        self.audio = bytearray()
        self.version = 0


class TurnManager:
    """One speaking turn per room, with timeouts so a room never wedges."""

    def __init__(self, timeouts: dict | None = None, on_change=None):
        self.timeouts = {**DEFAULT_TIMEOUTS, **(timeouts or {})}
        self.on_change = on_change
        self._turns: dict[str, Turn] = {}

    def current(self, room_id: str) -> Turn | None:
        return self._turns.get(room_id)

    def is_current(self, room_id: str, message_id: str) -> bool:
        turn = self._turns.get(room_id)
        return turn is not None and turn.message_id == message_id

    def snapshot(self, room_id: str) -> dict | None:
        turn = self._turns.get(room_id)
        if turn is None:
            return None
        return {
            "owner_id": turn.owner_id,
            "message_id": turn.message_id,
            "state": turn.state,
        }

    def request(self, room_id: str, participant_id: str) -> Turn:
        existing = self._turns.get(room_id)
        if existing is not None:
            raise TurnError("not_your_turn", "The other person is speaking.")
        turn = Turn(room_id, participant_id)
        self._turns[room_id] = turn
        self._changed(turn)
        return turn

    def _owned(self, room_id: str, participant_id: str) -> Turn:
        turn = self._turns.get(room_id)
        if turn is None or turn.owner_id != participant_id:
            raise TurnError("not_your_turn", "It is not your turn.")
        return turn

    def start(self, room_id: str, participant_id: str) -> Turn:
        turn = self._owned(room_id, participant_id)
        if turn.state != "granted":
            raise TurnError("wrong_state", "Turn is not ready to record.")
        turn.state = "recording"
        self._changed(turn)
        return turn

    def add_audio(self, room_id: str, participant_id: str, chunk: bytes) -> None:
        turn = self._owned(room_id, participant_id)
        if turn.state != "recording":
            raise TurnError("wrong_state", "Not recording.")
        if len(turn.audio) + len(chunk) > MAX_AUDIO_BYTES:
            raise TurnError(
                "audio_too_long", "Keep each turn under 30 seconds."
            )
        turn.audio.extend(chunk)

    def stop(self, room_id: str, participant_id: str) -> tuple[str, bytes]:
        turn = self._owned(room_id, participant_id)
        if turn.state != "recording":
            raise TurnError("wrong_state", "Not recording.")
        turn.state = "processing"
        audio = bytes(turn.audio)
        turn.audio = bytearray()
        self._changed(turn)
        return turn.message_id, audio

    def advance(self, room_id: str, message_id: str, state: str) -> bool:
        turn = self._turns.get(room_id)
        if turn is None or turn.message_id != message_id:
            return False
        turn.state = state
        self._changed(turn)
        return True

    def playback_completed(
        self, room_id: str, participant_id: str, message_id: str
    ) -> None:
        turn = self._turns.get(room_id)
        if turn is None or turn.message_id != message_id:
            raise TurnError("stale_message", "That message is no longer active.")
        if turn.owner_id == participant_id:
            raise TurnError("not_listener", "Only the listener can confirm playback.")
        if turn.state != "waiting_for_playback":
            raise TurnError("wrong_state", "Nothing is waiting for playback.")
        self.release(room_id, reason="completed")

    def cancel(self, room_id: str, participant_id: str) -> None:
        self._owned(room_id, participant_id)
        self.release(room_id, reason="cancelled")

    def release(self, room_id: str, reason: str = "released") -> None:
        turn = self._turns.pop(room_id, None)
        if turn is None:
            return
        turn.version += 1
        if self.on_change:
            self.on_change(room_id, None, reason, turn.message_id)

    def participant_left(self, room_id: str, participant_id: str) -> None:
        turn = self._turns.get(room_id)
        if turn is not None and turn.owner_id == participant_id:
            self.release(room_id, reason="owner_left")

    def drop_room(self, room_id: str) -> None:
        self.release(room_id, reason="room_closed")

    def _changed(self, turn: Turn) -> None:
        turn.version += 1
        version = turn.version
        timeout = self.timeouts.get(turn.state)
        if timeout:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                loop.call_later(timeout, self._expire, turn.room_id, version)
        if self.on_change:
            self.on_change(turn.room_id, self.snapshot(turn.room_id), None, turn.message_id)

    def _expire(self, room_id: str, version: int) -> None:
        turn = self._turns.get(room_id)
        if turn is None or turn.version != version:
            return  # stale timer; the turn already moved on
        logger.info("turn timed out room=%s state=%s", room_id, turn.state)
        self.release(room_id, reason="timeout")


turns = TurnManager()
