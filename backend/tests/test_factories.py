from fastapi.testclient import TestClient

from tests.conftest import GameFactory, SignupFactory, UserFactory


def test_factories_build_linked_rows(
    client: TestClient,
    make_user: UserFactory,
    make_game: GameFactory,
    make_signup: SignupFactory,
) -> None:
    host = make_user(name="Host")
    game = make_game(host=host, spots=4)
    player = make_user()
    make_signup(game, player)

    body = client.get(f"/games/{game.id}").json()

    assert body["host_name"] == "Host"
    assert body["spots_left"] == 3
    assert [p["id"] for p in body["players"]] == [player.id]
