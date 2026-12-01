import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ratelimit import hits

# Point the app at the throwaway test database before anything imports app.config.
# docker/initdb/01-test-db.sql creates it on first `docker compose up`.
# Set TEST_DATABASE_URL if your Postgres is not on localhost:5432.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://showup:showup@localhost:5432/showup_test"
)
os.environ.setdefault("JWT_SECRET", "test-only-secret-that-is-at-least-32-chars")

from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Game, Signup, SignupStatus, User  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


UserFactory = Callable[..., User]
GameFactory = Callable[..., Game]
SignupFactory = Callable[..., Signup]


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    """Build the test schema from the real migrations, once per test run."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    """Every test starts with empty tables."""
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f'TRUNCATE TABLE "{table.name}" RESTART IDENTITY CASCADE'))


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    hits.clear()


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers(db: Session) -> Callable[[str], dict[str, str]]:
    """auth_headers("Maya") -> Authorization header for the seeded user with that name."""

    def _headers(name: str) -> dict[str, str]:
        user = db.scalar(select(User).where(User.name == name))
        assert user is not None, f"no seeded user named {name}"
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}

    return _headers


# portions of the fixtures below were written with the assistance of AI
@pytest.fixture
def make_user(db: Session) -> UserFactory:
    """make_user(name="Maya", password="secret") -> a saved user. Every field is optional."""
    numbers = count(1)

    def factory(password: str | None = None, **fields: Any) -> User:
        n = next(numbers)
        values: dict[str, Any] = {
            "email": f"user{n}@test.com",
            "name": f"User {n}",
            "password_hash": hash_password(password) if password else "not-a-real-hash",
        }
        values.update(fields)
        user = User(**values)
        db.add(user)
        db.commit()
        return user

    return factory


@pytest.fixture
def make_game(db: Session, make_user: UserFactory) -> GameFactory:
    """make_game(host=some_user, spots=4) -> a saved game. Without a host, a new user hosts it."""

    def factory(host: User | None = None, **fields: Any) -> Game:
        values: dict[str, Any] = {
            "host_id": (host or make_user()).id,
            "sport": "soccer",
            "venue": "Test Field",
            "address": "1 Test St, Burnaby",
            "starts_at": datetime.now(UTC) + timedelta(days=3),
            "spots": 10,
        }
        values.update(fields)
        game = Game(**values)
        db.add(game)
        db.commit()
        return game

    return factory


@pytest.fixture
def make_signup(db: Session) -> SignupFactory:
    """make_signup(game, user) -> a saved signup, joined unless you pass a status."""

    def factory(game: Game, user: User, status: SignupStatus = SignupStatus.JOINED) -> Signup:
        signup = Signup(game_id=game.id, user_id=user.id, status=status)
        db.add(signup)
        db.commit()
        return signup

    return factory
