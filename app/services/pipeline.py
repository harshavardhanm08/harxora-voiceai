import base64
import logging
import time
from datetime import timedelta

from sqlalchemy import func, select

from app.api.events import error_event
from app.core.config import get_settings
from app.core.connections import manager
from app.core.turn_manager import turns
from app.db.models import Message, Participant, utcnow
from app.db.session import SessionLocal
from app.services import speech_to_text, text_to_speech, translator
from app.services.sarvam import ProviderError
from app.services.speech_to_text import AudioError

logger = logging.getLogger("app.pipeline")


async def _quota_exceeded(session, room_id: str) -> bool:
    settings = get_settings()
    if not settings.translation_enabled:
        return True
    since = utcnow() - timedelta(days=1)
    room_count = await session.scalar(
        select(func.count())
        .select_from(Message)
        .where(Message.room_id == room_id, Message.created_at >= since)
    )
    if room_count is not None and room_count >= settings.max_utterances_per_room_per_day:
        return True
    total = await session.scalar(
        select(func.count()).select_from(Message).where(Message.created_at >= since)
    )
    return total is not None and total >= settings.max_utterances_per_day


async def process_utterance(
    room_id: str, speaker_id: str, message_id: str, audio: bytes
) -> None:
    """STT -> translate -> save -> TTS -> deliver. Audio stays in memory."""
    started = time.monotonic()
    try:
        async with SessionLocal() as session:
            speaker = await session.get(Participant, speaker_id)
            result = await session.execute(
                select(Participant).where(
                    Participant.room_id == room_id, Participant.id != speaker_id
                )
            )
            listener = result.scalar_one_or_none()
            if speaker is None or listener is None:
                await _fail(room_id, speaker_id, "listener_offline",
                            "The other person has not joined yet.")
                return
            if not manager.is_online(room_id, listener.id):
                await _fail(room_id, speaker_id, "listener_offline",
                            "The other person is offline.")
                return
            if await _quota_exceeded(session, room_id):
                await _fail(room_id, speaker_id, "quota_exceeded",
                            "Daily translation limit reached for this room.")
                return
            source, target = speaker.spoken_language, listener.spoken_language
            listener_id = listener.id

            t0 = time.monotonic()
            transcript = await speech_to_text.transcribe(audio, source)
            logger.info("stt room=%s ms=%d", room_id, (time.monotonic() - t0) * 1000)
            if not turns.is_current(room_id, message_id):
                return
            if not transcript:
                await _fail(room_id, speaker_id, "no_speech",
                            "Didn't catch that. Please try again.")
                return

            t0 = time.monotonic()
            translated = await translator.translate(transcript, source, target)
            logger.info("translate room=%s ms=%d", room_id,
                        (time.monotonic() - t0) * 1000)
            if not turns.is_current(room_id, message_id):
                return

            message = Message(
                room_id=room_id,
                speaker_id=speaker_id,
                source_language=source,
                target_language=target,
                original_text=transcript,
                translated_text=translated,
            )
            session.add(message)
            await session.commit()
            await session.refresh(message)
            saved_id, created = message.id, message.created_at.isoformat()

            turns.advance(room_id, message_id, "delivering")
            t0 = time.monotonic()
            speech = await text_to_speech.synthesize(translated, target)
            logger.info("tts room=%s ms=%d", room_id, (time.monotonic() - t0) * 1000)
            if not turns.is_current(room_id, message_id):
                return

        payload = {
            "message_id": message_id,
            "id": saved_id,
            "speaker_id": speaker_id,
            "source_language": source,
            "target_language": target,
            "original_text": transcript,
            "translated_text": translated,
            "created_at": created,
        }
        await manager.send(room_id, listener_id, {
            "type": "translation_ready",
            **payload,
            "audio_base64": base64.b64encode(speech).decode(),
            "audio_mime": "audio/mpeg",
        })
        await manager.send(room_id, speaker_id, {"type": "message_sent", **payload})
        turns.advance(room_id, message_id, "waiting_for_playback")
        logger.info("utterance done room=%s total_ms=%d", room_id,
                    (time.monotonic() - started) * 1000)
    except AudioError as exc:
        await _fail(room_id, speaker_id, "audio_rejected", str(exc))
    except ProviderError:
        await _fail(room_id, speaker_id, "provider_error",
                    "Speech service is unavailable. Please try again.")
    except Exception:
        logger.exception("pipeline failed room=%s", room_id)
        await _fail(room_id, speaker_id, "internal_error",
                    "Something went wrong. Please try again.")


async def _fail(room_id: str, speaker_id: str, code: str, message: str) -> None:
    await manager.send(room_id, speaker_id, error_event(code, message))
    turns.release(room_id, reason=code)
