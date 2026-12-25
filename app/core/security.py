import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import get_settings


class TokenError(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(participant_id: str, room_id: str) -> str:
    settings = get_settings()
    payload = {
        "pid": participant_id,
        "rid": room_id,
        "exp": int(time.time()) + settings.token_ttl_seconds,
    }
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(settings.token_secret.encode(), body.encode(), hashlib.sha256)
    return f"{body}.{_b64(sig.digest())}"


def verify_token(token: str) -> dict:
    settings = get_settings()
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(
            settings.token_secret.encode(), body.encode(), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected, _unb64(sig)):
            raise TokenError("bad signature")
        payload = json.loads(_unb64(body))
    except TokenError:
        raise
    except Exception as exc:
        raise TokenError("malformed token") from exc
    if payload.get("exp", 0) < int(time.time()):
        raise TokenError("token expired")
    if not payload.get("pid") or not payload.get("rid"):
        raise TokenError("missing claims")
    return payload


def new_rejoin_key() -> str:
    return secrets.token_urlsafe(32)


def hash_rejoin_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def check_rejoin_key(key: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    return hmac.compare_digest(hash_rejoin_key(key), stored_hash)
