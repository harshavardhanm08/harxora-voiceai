import asyncio
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    JoinOut,
    JoinRequest,
    MessageOut,
    ParticipantOut,
    RejoinOut,
    RejoinRequest,
    RoomOut,
)
from app.core.config import get_settings
from app.core.connections import manager
from app.core.rate_limit import LIMITS, limiter
from app.core.security import (
    TokenError,
    check_rejoin_key,
    hash_rejoin_key,
    make_token,
    new_rejoin_key,
    verify_token,
)
from app.core.turn_manager import turns
from app.db.models import Message, Participant, Room, TurnEvent, utcnow
from app.db.session import get_session

router = APIRouter(prefix="/api/rooms", tags=["rooms"])

# No 0/O or 1/I/L, so codes survive being read aloud or typed from paper.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_join_lock = asyncio.Lock()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_check(request: Request, action: str) -> None:
    limit, window = LIMITS[action]
    if not limiter.allow(f"{action}:{client_ip(request)}", limit, window):
        raise HTTPException(429, "Too many attempts. Please wait a minute.")


async def find_room(session: AsyncSession, room_ref: str) -> Room | None:
    room = await session.get(Room, room_ref)
    if room is not None:
        return room
    result = await session.execute(
        select(Room).where(Room.room_code == room_ref.strip().upper())
    )
    return result.scalar_one_or_none()


async def room_out(session: AsyncSession, room: Room) -> RoomOut:
    result = await session.execute(
        select(Participant).where(Participant.room_id == room.id)
    )
    participants = [
        ParticipantOut(
            id=p.id,
            display_name=p.display_name,
            spoken_language=p.spoken_language,
            online=manager.is_online(room.id, p.id),
        )
        for p in result.scalars()
    ]
    return RoomOut(
        id=room.id, room_code=room.room_code, status=room.status,
        participants=participants,
    )


async def require_room_token(
    request: Request, session: AsyncSession, room_ref: str
) -> tuple[Room, dict]:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Missing token")
    try:
        payload = verify_token(auth[7:].strip())
    except TokenError:
        raise HTTPException(401, "Invalid or expired token")
    room = await find_room(session, room_ref)
    if room is None or room.id != payload["rid"]:
        raise HTTPException(403, "Token is not for this room")
    return room, payload


@router.post("", response_model=RoomOut, status_code=201)
async def create_room(request: Request, session: AsyncSession = Depends(get_session)):
    rate_check(request, "create_room")
    settings = get_settings()
    count = await session.scalar(
        select(func.count()).select_from(Room).where(Room.status == "open")
    )
    if count is not None and count >= settings.max_rooms:
        raise HTTPException(503, "Server is at capacity. Try again later.")
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        exists = await session.scalar(
            select(func.count()).select_from(Room).where(Room.room_code == code)
        )
        if not exists:
            break
    room = Room(room_code=code)
    session.add(room)
    await session.commit()
    await session.refresh(room)
    return await room_out(session, room)


@router.post("/{room_ref}/join", response_model=JoinOut)
async def join_room(
    room_ref: str,
    body: JoinRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    rate_check(request, "join")
    async with _join_lock:
        room = await find_room(session, room_ref)
        if room is None:
            raise HTTPException(404, "Room not found")
        if room.status != "open":
            raise HTTPException(410, "This room is closed")
        count = await session.scalar(
            select(func.count())
            .select_from(Participant)
            .where(Participant.room_id == room.id)
        )
        if count is not None and count >= 2:
            raise HTTPException(409, "That room already has two people.")
        rejoin_key = new_rejoin_key()
        participant = Participant(
            room_id=room.id,
            display_name=body.display_name.strip(),
            spoken_language=body.spoken_language,
            rejoin_key_hash=hash_rejoin_key(rejoin_key),
        )
        session.add(participant)
        await session.commit()
        await session.refresh(participant)
        return JoinOut(
            token=make_token(participant.id, room.id),
            participant_id=participant.id,
            room=await room_out(session, room),
            rejoin_key=rejoin_key,
        )


@router.post("/{room_ref}/rejoin", response_model=RejoinOut)
async def rejoin_room(
    room_ref: str,
    body: RejoinRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    rate_check(request, "rejoin")
    room = await find_room(session, room_ref)
    if room is None:
        raise HTTPException(404, "Room not found")
    if room.status != "open":
        raise HTTPException(410, "This room is closed")
    participant = await session.get(Participant, body.participant_id)
    if (
        participant is None
        or participant.room_id != room.id
        or not check_rejoin_key(body.rejoin_key, participant.rejoin_key_hash)
    ):
        raise HTTPException(403, "Could not rejoin this room")
    return RejoinOut(
        token=make_token(participant.id, room.id),
        participant_id=participant.id,
        room=await room_out(session, room),
    )


@router.get("/{room_ref}", response_model=RoomOut)
async def room_status(
    room_ref: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    room, _ = await require_room_token(request, session, room_ref)
    return await room_out(session, room)


@router.get("/{room_ref}/history", response_model=list[MessageOut])
async def room_history(
    room_ref: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    room, _ = await require_room_token(request, session, room_ref)
    result = await session.execute(
        select(Message)
        .where(Message.room_id == room.id)
        .order_by(Message.created_at)
        .limit(200)
    )
    return [
        MessageOut(
            id=m.id,
            speaker_id=m.speaker_id,
            source_language=m.source_language,
            target_language=m.target_language,
            original_text=m.original_text,
            translated_text=m.translated_text,
            created_at=m.created_at.isoformat(),
        )
        for m in result.scalars()
    ]


@router.delete("/{room_ref}", status_code=204)
async def close_room(
    room_ref: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    room, _ = await require_room_token(request, session, room_ref)
    room.status = "closed"
    room.closed_at = utcnow()
    # Closing a room deletes its transcripts right away, not at retention.
    await session.execute(delete(Message).where(Message.room_id == room.id))
    await session.execute(delete(TurnEvent).where(TurnEvent.room_id == room.id))
    await session.commit()
    turns.drop_room(room.id)
    await manager.broadcast(room.id, {"type": "room_closed"})
    await manager.close_room(room.id, code=4410)
