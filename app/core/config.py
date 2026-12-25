import secrets
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite+aiosqlite:///./harxora-voiceai.db"
    sarvam_api_key: str = ""
    token_secret: str = ""
    token_ttl_seconds: int = 7200
    allowed_origins: str = ""
    allowed_hosts: str = ""
    max_rooms: int = 200
    max_utterances_per_room_per_day: int = 200
    max_utterances_per_day: int = 2000
    translation_enabled: bool = True
    retention_days: int = 7
    sentry_dsn: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def hosts(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    def validate_for_production(self) -> None:
        if not self.is_production:
            return
        if len(self.token_secret) < 32:
            raise RuntimeError(
                "TOKEN_SECRET must be set to at least 32 characters in production"
            )
        if not self.sarvam_api_key:
            raise RuntimeError("SARVAM_API_KEY must be set in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_for_production()
    if not settings.token_secret:
        # Dev convenience only: tokens reset on restart. Production
        # is rejected above when the secret is missing or weak.
        settings.token_secret = secrets.token_hex(32)
    return settings
