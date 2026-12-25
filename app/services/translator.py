from app.services.sarvam import ProviderError, check_language, get_client, wrap_error

MAX_CHARS = 2000


async def translate(text: str, source: str, target: str, client=None) -> str:
    check_language(source)
    check_language(target)
    if not text.strip():
        return text
    if len(text) > MAX_CHARS:
        raise ProviderError("Text is too long to translate")
    if source == target:
        return text
    client = client or get_client()
    try:
        # sarvam-translate:v1 keeps meaning better than mayura:v1 for
        # Hindi -> Telugu in my testing; mayura dropped words.
        response = await client.text.translate(
            input=text,
            source_language_code=source,
            target_language_code=target,
            model="sarvam-translate:v1",
            mode="formal",
        )
    except ProviderError:
        raise
    except Exception as exc:
        raise wrap_error(exc) from exc
    translated = getattr(response, "translated_text", None)
    if translated is None and isinstance(response, dict):
        translated = response.get("translated_text")
    if not translated:
        raise ProviderError("Translation returned no text")
    return translated
