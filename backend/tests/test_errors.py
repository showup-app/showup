from fastapi.testclient import TestClient


def test_not_found_has_detail(client: TestClient) -> None:
    r = client.get("/games/676767")
    assert r.status_code == 404
    assert r.json() == {"detail": "Game not found"}


def test_unauthorized_has_detail_and_header(client: TestClient) -> None:
    r = client.get("/auth/me")
    assert r.status_code == 401
    assert r.json() == {"detail": "Not authenticated"}
    assert r.headers["www-authenticate"] == "Bearer"
