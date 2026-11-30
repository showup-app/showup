"""Each one raises a domain error from app.errors, so a route can call it
in a single line and every message lives in one place."""

from datetime import UTC, datetime, timedelta

from app.errors import ConflictError, ForbiddenError
from app.models import Game, GameStatus, User
from app.reputation import MARK_WINDOW_DAYS


def require_host(game: Game, user: User) -> None:
    if game.host_id != user.id:
        raise ForbiddenError("Only the host can do this")


def require_not_cancelled(game: Game) -> None:
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is cancelled")


def require_not_started(game: Game) -> None:
    if game.starts_at <= datetime.now(UTC):
        raise ConflictError("Game has already started")


def require_editable(game: Game) -> None:
    """A cancelled or played game cannot change."""
    if game.status in (GameStatus.CANCELLED, GameStatus.PLAYED):
        raise ConflictError(f"Game is {game.status.value}")


def require_cancellable(game: Game) -> None:
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is already cancelled")
    if game.status == GameStatus.PLAYED:
        raise ConflictError("Game has already been played")


def require_marking_open(game: Game, now: datetime) -> None:
    """Attendance can be marked from kickoff until MARK_WINDOW_DAYS later."""
    if now < game.starts_at:
        raise ConflictError("Game has not started yet")
    if now > game.starts_at + timedelta(days=MARK_WINDOW_DAYS):
        raise ConflictError(
            f"Attendance can only be marked within {MARK_WINDOW_DAYS} days of kickoff"
        )
