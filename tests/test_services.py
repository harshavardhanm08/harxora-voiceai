import asyncio
import base64

import pytest

from app.services import speech_to_text, text_to_speech, translator
from app.services.sarvam import ProviderError
from app.services.speech_to_text import AudioError


class FakeTranslate:
    async def translate(self, **kwargs):
        assert kwargs["model"] == "sarvam-translate:v1"
        return type("R", (), {"translated_text": "नमस्ते"})()


class FakeClient:
    def __init__(self):
        self.text = FakeTranslate()
        self.speech_to_text = self
        self.text_to_speech = self

    async def transcribe(self, **kwargs):
        assert kwargs["model"] == "saaras:v4"
        assert kwargs["file"][0].endswith(".wav")
        return type("R", (), {"transcript": "  నమస్కారం  "})()

    async def convert(self, **kwargs):
        assert kwargs["model"] == "bulbul:v4-flash"
        chunk = base64.b64encode(b"fake-mp3").decode()
        return type("R", (), {"audios": [chunk]})()


def run(coro):
    return asyncio.run(coro)


def test_translate_same_language_passthrough():
    assert run(translator.translate("hello", "en-IN", "en-IN")) == "hello"


def test_translate_uses_sarvam_model():
    result = run(translator.translate("నమస్కారం", "te-IN", "hi-IN", client=FakeClient()))
    assert result == "नमस्ते"


def test_translate_rejects_long_text_and_bad_language():
    with pytest.raises(ProviderError):
        run(translator.translate("x" * 2001, "en-IN", "hi-IN", client=FakeClient()))
    with pytest.raises(ProviderError):
        run(translator.translate("hi", "fr-FR", "hi-IN", client=FakeClient()))


def test_audio_checks():
    with pytest.raises(AudioError):
        speech_to_text.check_audio(b"\x00")  # odd byte count
    with pytest.raises(AudioError):
        speech_to_text.check_audio(b"\x00\x00" * 100)  # too short
    with pytest.raises(AudioError):
        speech_to_text.check_audio(b"\x00\x00" * 16000 * 30)  # 30 s
    speech_to_text.check_audio(b"\x00\x00" * 16000)  # 1 s is fine


def test_wav_header():
    wav = speech_to_text.pcm_to_wav(b"\x01\x02" * 10)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    assert len(wav) == 44 + 20


def test_transcribe_strips():
    pcm = b"\x00\x00" * 16000
    assert run(speech_to_text.transcribe(pcm, "te-IN", client=FakeClient())) == "నమస్కారం"


def test_synthesize_decodes_and_empty():
    assert run(text_to_speech.synthesize("नमस्ते", "hi-IN", client=FakeClient())) == b"fake-mp3"
    assert run(text_to_speech.synthesize("  ", "hi-IN")) == b""
    with pytest.raises(ProviderError):
        run(text_to_speech.synthesize("x" * 2501, "hi-IN", client=FakeClient()))
