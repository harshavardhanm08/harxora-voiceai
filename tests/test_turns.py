import asyncio

import pytest

from app.core.turn_manager import TurnError, TurnManager


def test_full_turn_lifecycle():
    turns = TurnManager()
    turn = turns.request("room1", "alice")
    with pytest.raises(TurnError) as exc:
        turns.request("room1", "bob")
    assert exc.value.code == "not_your_turn"
    turns.start("room1", "alice")
    turns.add_audio("room1", "alice", b"\x00\x00" * 1600)
    message_id, audio = turns.stop("room1", "alice")
    assert message_id == turn.message_id and len(audio) == 3200
    assert turns.is_current("room1", message_id)
    turns.advance("room1", message_id, "waiting_for_playback")
    with pytest.raises(TurnError) as exc:
        turns.playback_completed("room1", "alice", message_id)
    assert exc.value.code == "not_listener"
    turns.playback_completed("room1", "bob", message_id)
    assert turns.current("room1") is None


def test_audio_cap_and_cancel():
    turns = TurnManager()
    turns.request("r", "alice")
    turns.start("r", "alice")
    with pytest.raises(TurnError) as exc:
        turns.add_audio("r", "alice", b"\x00" * (16000 * 2 * 30 + 2))
    assert exc.value.code == "audio_too_long"
    turns.cancel("r", "alice")
    assert turns.current("r") is None


def test_owner_leaving_frees_turn():
    turns = TurnManager()
    turns.request("r", "alice")
    turns.participant_left("r", "bob")
    assert turns.current("r") is not None
    turns.participant_left("r", "alice")
    assert turns.current("r") is None


def test_timeout_frees_stuck_turn():
    async def scenario():
        turns = TurnManager(timeouts={"granted": 0.05})
        turns.request("r", "alice")
        await asyncio.sleep(0.12)
        assert turns.current("r") is None

    asyncio.run(scenario())


def test_stale_timer_does_not_kill_new_state():
    async def scenario():
        turns = TurnManager(timeouts={"granted": 0.05, "recording": 5})
        turns.request("r", "alice")
        turns.start("r", "alice")  # bumps version; granted timer is stale
        await asyncio.sleep(0.12)
        assert turns.current("r") is not None
        assert turns.current("r").state == "recording"

    asyncio.run(scenario())
