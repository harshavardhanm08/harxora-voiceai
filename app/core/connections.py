import logging

logger = logging.getLogger("app.connections")


class ConnectionManager:
    """Live sockets keyed by room, then participant. One tab per person."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, object]] = {}

    def add(self, room_id: str, participant_id: str, socket):
        room = self._rooms.setdefault(room_id, {})
        replaced = room.get(participant_id)
        room[participant_id] = socket
        return replaced

    def remove(self, room_id: str, participant_id: str, socket) -> bool:
        room = self._rooms.get(room_id, {})
        if room.get(participant_id) is not socket:
            return False  # already replaced by a newer tab
        del room[participant_id]
        if not room:
            self._rooms.pop(room_id, None)
        return True

    def is_online(self, room_id: str, participant_id: str) -> bool:
        return participant_id in self._rooms.get(room_id, {})

    def online_ids(self, room_id: str) -> set[str]:
        return set(self._rooms.get(room_id, {}))

    async def send(self, room_id: str, participant_id: str, event: dict) -> bool:
        socket = self._rooms.get(room_id, {}).get(participant_id)
        if socket is None:
            return False
        try:
            await socket.send_json(event)
            return True
        except Exception:
            logger.info("send failed room=%s participant=%s", room_id, participant_id)
            return False

    async def broadcast(self, room_id: str, event: dict, exclude: str | None = None):
        for participant_id in list(self._rooms.get(room_id, {})):
            if participant_id != exclude:
                await self.send(room_id, participant_id, event)

    async def close_room(self, room_id: str, code: int = 4410):
        sockets = list(self._rooms.pop(room_id, {}).values())
        for socket in sockets:
            try:
                await socket.close(code=code)
            except Exception:
                pass


manager = ConnectionManager()
