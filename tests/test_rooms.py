from tests.conftest import make_room_with_two


def test_health_and_ready(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["translation_configured"] is False


def test_security_headers(client):
    headers = client.get("/api/health").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert "microphone=(self)" in headers["permissions-policy"]


def test_create_join_and_third_person_rejected(client):
    code, first, second = make_room_with_two(client)
    assert len(code) == 6
    third = client.post(
        f"/api/rooms/{code}/join",
        json={"display_name": "Extra", "spoken_language": "en-IN"},
    )
    assert third.status_code == 409
    assert first["rejoin_key"]
    assert first["token"] != second["token"]


def test_join_unknown_room_and_bad_language(client):
    missing = client.post(
        "/api/rooms/ZZZZZZ/join",
        json={"display_name": "A", "spoken_language": "en-IN"},
    )
    assert missing.status_code == 404
    room = client.post("/api/rooms").json()
    bad = client.post(
        f"/api/rooms/{room['room_code']}/join",
        json={"display_name": "A", "spoken_language": "fr-FR"},
    )
    assert bad.status_code == 422


def test_history_and_delete_need_token(client):
    code, first, _ = make_room_with_two(client)
    assert client.get(f"/api/rooms/{code}/history").status_code == 401
    assert client.delete(f"/api/rooms/{code}").status_code == 401
    headers = {"Authorization": f"Bearer {first['token']}"}
    assert client.get(f"/api/rooms/{code}/history", headers=headers).json() == []
    assert client.delete(f"/api/rooms/{code}", headers=headers).status_code == 204
    closed = client.post(
        f"/api/rooms/{code}/join",
        json={"display_name": "Late", "spoken_language": "en-IN"},
    )
    assert closed.status_code == 410


def test_token_for_other_room_rejected(client):
    code, first, _ = make_room_with_two(client)
    other = client.post("/api/rooms").json()
    headers = {"Authorization": f"Bearer {first['token']}"}
    response = client.get(f"/api/rooms/{other['room_code']}/history", headers=headers)
    assert response.status_code == 403


def test_rejoin_with_key(client):
    code, first, _ = make_room_with_two(client)
    ok = client.post(
        f"/api/rooms/{code}/rejoin",
        json={"participant_id": first["participant_id"],
              "rejoin_key": first["rejoin_key"]},
    )
    assert ok.status_code == 200
    assert ok.json()["token"]
    wrong = client.post(
        f"/api/rooms/{code}/rejoin",
        json={"participant_id": first["participant_id"], "rejoin_key": "nope"},
    )
    assert wrong.status_code == 403


def test_rate_limit_on_room_creation(client):
    codes = [client.post("/api/rooms").status_code for _ in range(12)]
    assert 429 in codes
