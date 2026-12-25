from app.core.config import get_settings

SUPPORTED_LANGUAGES = ("te-IN", "hi-IN", "en-IN")

_client = None


class ProviderError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def check_language(language: str) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise ProviderError(f"Unsupported language: {language}")
    return language


def get_client():
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.sarvam_api_key:
            raise ProviderError("SARVAM_API_KEY is not configured")
        from sarvamai import AsyncSarvamAI

        # The SDK retries 5xx/408/409/429 itself; no extra retry loop here.
        _client = AsyncSarvamAI(
            api_subscription_key=settings.sarvam_api_key, timeout=15
        )
    return _client


def wrap_error(exc: Exception) -> ProviderError:
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    return ProviderError("Speech service request failed", status=status)
