import pytest
from starlette.websockets import WebSocketDisconnect

from tests.conftest import make_room_with_two


def ws_url(code, token):
    return f"/ws/rooms/{code}?token={token}"


def test_two_people_join_and_presence(client):
    code, first, second = make_room_with_two(client)
    with client.websocket_connect(ws_url(code, first["token"])) as ws1:
        joined = ws1.receive_json()
        assert joined["type"] == "room_joined"
        assert len(joined["participants"]) == 2
        with client.websocket_connect(ws_url(code, second["token"])) as ws2:
            assert ws2.receive_json()["type"] == "room_joined"
            event = ws1.receive_json()
            assert event["type"] == "participant_joined"


def test_bad_token_close_code(client):
    code, first, _ = make_room_with_two(client)
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(ws_url(code, "bad.token")) as ws:
            ws.receive_json()
    assert exc.value.code == 4401


def test_turn_grant_and_denial(client):
    code, first, second = make_room_with_two(client)
    with client.websocket_connect(ws_url(code, first["token"])) as ws1:
        ws1.receive_json()
        with client.websocket_connect(ws_url(code, second["token"])) as ws2:
            ws2.receive_json()
            ws1.receive_json()  # participant_joined
            ws1.send_json({"type": "request_turn"})
            granted = None
            for _ in range(3):
                event = ws1.receive_json()
                if event["type"] == "turn_granted":
                    granted = event
                    break
            assert granted and granted["message_id"]
            ws2.send_json({"type": "request_turn"})
            denied = None
            for _ in range(3):
                event = ws2.receive_json()
                if event["type"] == "turn_denied":
                    denied = event
                    break
            assert denied and denied["code"] == "not_your_turn"
            ws1.send_json({"type": "cancel_turn"})


def test_replaced_tab_close_code(client):
    code, first, _ = make_room_with_two(client)
    with client.websocket_connect(ws_url(code, first["token"])) as ws1:
        ws1.receive_json()
        with client.websocket_connect(ws_url(code, first["token"])) as ws2:
            ws2.receive_json()
            with pytest.raises(WebSocketDisconnect) as exc:
                while True:
                    ws1.receive_json()
            assert exc.value.code == 4000
