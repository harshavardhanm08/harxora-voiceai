import struct

from app.services.sarvam import ProviderError, check_language, get_client, wrap_error

SAMPLE_RATE = 16000
BYTES_PER_SECOND = SAMPLE_RATE * 2  # mono 16-bit


class AudioError(Exception):
    pass


def check_audio(pcm: bytes) -> None:
    if len(pcm) % 2:
        raise AudioError("Recording is corrupted. Please try again.")
    seconds = len(pcm) / BYTES_PER_SECOND
    if seconds < 0.3:
        raise AudioError("Recording is too short. Hold the button and speak.")
    if seconds >= 30:
        raise AudioError("Recording is too long. Keep each turn under 30 seconds.")


def pcm_to_wav(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm),
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        1,  # mono
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        len(pcm),
    )
    return header + pcm


async def transcribe(pcm: bytes, language: str, client=None) -> str:
    check_language(language)
    check_audio(pcm)
    client = client or get_client()
    try:
        response = await client.speech_to_text.transcribe(
            file=("utterance.wav", pcm_to_wav(pcm), "audio/wav"),
            model="saaras:v4",
            mode="transcribe",
            language_code=language,
            input_audio_codec="wav",
        )
    except ProviderError:
        raise
    except Exception as exc:
        raise wrap_error(exc) from exc
    transcript = getattr(response, "transcript", None)
    if transcript is None and isinstance(response, dict):
        transcript = response.get("transcript")
    return (transcript or "").strip()
