import base64
import binascii

from app.services.sarvam import ProviderError, check_language, get_client, wrap_error

MAX_CHARS = 2500
SPEAKERS = {
    "te-IN": "kavitha_te_conversation",
    "hi-IN": "shreya_hi_conversational",
    "en-IN": "simran_en_conversation",
}


async def synthesize(text: str, language: str, client=None) -> bytes:
    check_language(language)
    if not text.strip():
        return b""
    if len(text) > MAX_CHARS:
        raise ProviderError("Text is too long to speak")
    client = client or get_client()
    try:
        response = await client.text_to_speech.convert(
            text=text,
            language_code=language,
            speaker=SPEAKERS[language],
            model="bulbul:v4-flash",
            output_audio_codec="mp3",
            enable_preprocessing=True,
        )
    except ProviderError:
        raise
    except Exception as exc:
        raise wrap_error(exc) from exc
    audios = getattr(response, "audios", None)
    if audios is None and isinstance(response, dict):
        audios = response.get("audios")
    if not audios:
        raise ProviderError("Speech synthesis returned no audio")
    try:
        audio = b"".join(base64.b64decode(chunk) for chunk in audios)
    except (binascii.Error, ValueError) as exc:
        raise ProviderError("Speech synthesis returned invalid audio") from exc
    if not audio:
        raise ProviderError("Speech synthesis returned no audio")
    return audio
