from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["te-IN", "hi-IN", "en-IN"]


class JoinRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=40)
    spoken_language: Language


class RejoinRequest(BaseModel):
    participant_id: str = Field(min_length=1, max_length=64)
    rejoin_key: str = Field(min_length=1, max_length=200)


class ParticipantOut(BaseModel):
    id: str
    display_name: str
    spoken_language: str
    online: bool = False


class RoomOut(BaseModel):
    id: str
    room_code: str
    status: str
    participants: list[ParticipantOut] = []


class JoinOut(BaseModel):
    token: str
    participant_id: str
    room: RoomOut
    rejoin_key: str


class RejoinOut(BaseModel):
    token: str
    participant_id: str
    room: RoomOut


class MessageOut(BaseModel):
    id: str
    speaker_id: str
    source_language: str
    target_language: str
    original_text: str
    translated_text: str
    created_at: str
