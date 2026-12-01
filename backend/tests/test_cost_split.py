from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import GameFactory, SignupFactory, UserFactory


def test_detail_has_cost_per_player(client: TestClient, make_game: GameFactory) -> None:
    game = make_game(spots=10, cost=Decimal("55.00"))  # 55.00 / (10 + 1)
    body = client.get(f"/games/{game.id}").json()
    assert body["cost"] == 55.0
    assert body["cost_per_player"] == 5.0


def test_list_has_cost_per_player(client: TestClient, make_game: GameFactory) -> None:
    make_game(spots=10, cost=Decimal("55.00"))
    assert client.get("/games").json()[0]["cost_per_player"] == 5.0


def test_cost_per_player_rounds_to_the_cent(client: TestClient, make_game: GameFactory) -> None:
    game = make_game(spots=2, cost=Decimal("10.00"))  # 10 / 3
    assert client.get(f"/games/{game.id}").json()["cost_per_player"] == 3.33


def test_free_game(client: TestClient, make_game: GameFactory) -> None:
    game = make_game(cost=Decimal("0"))
    assert client.get(f"/games/{game.id}").json()["cost_per_player"] == 0.0


def test_cost_per_player_does_not_change_when_someone_joins(
    client: TestClient,
    make_game: GameFactory,
    make_user: UserFactory,
    make_signup: SignupFactory,
) -> None:
    game = make_game(spots=10, cost=Decimal("55.00"))
    before = client.get(f"/games/{game.id}").json()["cost_per_player"]
    make_signup(game, make_user())
    after = client.get(f"/games/{game.id}").json()["cost_per_player"]
    assert before == after == 5.0
