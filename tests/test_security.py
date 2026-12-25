import pytest

from app.core.security import (
    TokenError,
    check_rejoin_key,
    hash_rejoin_key,
    make_token,
    new_rejoin_key,
    verify_token,
)


def test_token_roundtrip_and_tamper():
    token = make_token("participant-1", "room-1")
    payload = verify_token(token)
    assert payload["pid"] == "participant-1" and payload["rid"] == "room-1"
    body, sig = token.split(".")
    with pytest.raises(TokenError):
        verify_token(body + "." + sig[::-1])
    with pytest.raises(TokenError):
        verify_token("not-a-token")


def test_rejoin_key_hashing():
    key = new_rejoin_key()
    stored = hash_rejoin_key(key)
    assert key not in stored
    assert check_rejoin_key(key, stored)
    assert not check_rejoin_key("wrong", stored)
    assert not check_rejoin_key(key, None)
