from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.deps import CurrentUser, DbDep, OptionalUser
from app.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnprocessableError,
)
from app.models import Attendance, Game, GameStatus, Signup, SignupStatus, User
from app.reputation import MARK_WINDOW_DAYS, effective_min_reputation, recompute
from app.schemas.game_requests import AttendanceIn, GameCreate, GameUpdate
from app.schemas.game_responses import GameDetailOut, GameOut, GameSummaryOut
from app.services.games import game_detail, get_game_or_404, joined_count, search_games

router = APIRouter(prefix="/games", tags=["games"])


# ---------- helpers ----------


def _require_host(game: Game, user: User) -> None:
    if game.host_id != user.id:
        raise ForbiddenError("Only the host can do this")


# ---------- reading ----------


@router.get("", response_model=list[GameSummaryOut])
def list_games(
    db: DbDep,
    user: OptionalUser,
    sport: str | None = Query(None, description="Only this sport, case-insensitive"),
    location: str | None = Query(
        None,
        min_length=2,
        max_length=100,
        description="Only games whose venue or address contains this text, e.g. burnaby",
    ),
    include_past: bool = Query(False, description="Also return games that already started"),
    following: bool = Query(
        False,
        description="Only games where a player you follow is hosting or has joined. Needs a token",
    ),
) -> list[GameSummaryOut]:
    """Upcoming games, soonest first, each with its host, places left, the minimum that applies
    right now and, if a token is sent, whether the caller has joined and which players they
    follow are in it. Cancelled games are never listed."""
    if following and user is None:
        # "People I follow" has no meaning without a "me".
        raise UnauthorizedError("Not authenticated")
    return search_games(
        db,
        user,
        sport=sport,
        location=location,
        include_past=include_past,
        following=following,
    )


@router.get("/{game_id}", response_model=GameDetailOut)
def get_game(game_id: int, db: DbDep, user: OptionalUser) -> GameDetailOut:
    """One game with its host, the players who have joined (oldest signup first), and the
    reputation requirement that applies right now."""
    return game_detail(db, game_id, user)


# ---------- hosting ----------


@router.post("", status_code=status.HTTP_201_CREATED, response_model=GameOut)
def create_game(body: GameCreate, db: DbDep, user: CurrentUser) -> Game:
    """Post a game. The caller becomes the host."""
    game = Game(host_id=user.id, **body.model_dump())
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.patch("/{game_id}", response_model=GameOut)
def update_game(game_id: int, body: GameUpdate, db: DbDep, user: CurrentUser) -> Game:
    """Change a game's details. Host only. Cancelled or played games cannot change."""
    game = get_game_or_404(db, game_id)
    _require_host(game, user)
    if game.status in (GameStatus.CANCELLED, GameStatus.PLAYED):
        raise ConflictError(f"Game is {game.status.value}")
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise UnprocessableError("Nothing to update")
    for field, value in changes.items():
        setattr(game, field, value)
    if "spots" in changes:
        game.status = (
            GameStatus.FULL if joined_count(db, game.id) >= game.spots else GameStatus.OPEN
        )
    db.commit()
    db.refresh(game)
    return game


@router.post("/{game_id}/cancel", response_model=GameOut)
def cancel_game(game_id: int, db: DbDep, user: CurrentUser) -> Game:
    """Cancel a game. Host only. The row stays so players can be told later."""
    game = get_game_or_404(db, game_id)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is already cancelled")
    if game.status == GameStatus.PLAYED:
        raise ConflictError("Game has already been played")
    game.status = GameStatus.CANCELLED
    db.commit()
    db.refresh(game)
    return game


# ---------- playing ----------
# Join, leave and remove player written with AI assistance (Claude)


@router.post("/{game_id}/join", status_code=status.HTTP_201_CREATED, response_model=GameDetailOut)
def join_game(game_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Take a spot. Rejected when the game is full, cancelled, started, or below your reputation."""
    game = get_game_or_404(db, game_id, lock=True)
    if game.host_id == user.id:
        raise ConflictError("Hosts are already in their own game")
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is cancelled")
    if game.starts_at <= datetime.now(UTC):
        raise ConflictError("Game has already started")
    required = effective_min_reputation(game)
    if user.reputation < required:
        raise ForbiddenError(
            f"This game needs a reputation of {required}; yours is {user.reputation}"
        )

    signup = db.scalar(select(Signup).where(Signup.game_id == game.id, Signup.user_id == user.id))
    if signup is not None and signup.status == SignupStatus.JOINED:
        raise ConflictError("You have already joined this game")
    if signup is not None and signup.status == SignupStatus.REMOVED:
        raise ForbiddenError("The host removed you from this game")

    joined = joined_count(db, game.id)
    if joined >= game.spots:
        raise ConflictError("Game is full")

    if signup is None:
        db.add(Signup(game_id=game.id, user_id=user.id, status=SignupStatus.JOINED))
    else:
        signup.status = SignupStatus.JOINED
    if joined + 1 >= game.spots:
        game.status = GameStatus.FULL
    db.commit()
    return game_detail(db, game.id, user)


@router.delete("/{game_id}/join", response_model=GameDetailOut)
def leave_game(game_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Give up your spot. Frees the game if it was full. Not after kickoff: the roster freezes
    so the host can mark who showed up."""
    game = get_game_or_404(db, game_id, lock=True)
    if game.starts_at <= datetime.now(UTC):
        raise ConflictError("Game has already started")
    signup = db.scalar(
        select(Signup).where(
            Signup.game_id == game.id,
            Signup.user_id == user.id,
            Signup.status == SignupStatus.JOINED,
        )
    )
    if signup is None:
        raise NotFoundError("You are not in this game")
    db.delete(signup)
    if game.status == GameStatus.FULL:
        game.status = GameStatus.OPEN
    db.commit()
    return game_detail(db, game.id, user)


@router.delete("/{game_id}/players/{user_id}", response_model=GameDetailOut)
def remove_player(game_id: int, user_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Host takes a player off the roster. The signup is kept as removed, so the player cannot
    rejoin and the history shows a removal rather than a leave. Not after kickoff: the roster
    freezes so the host can mark who showed up."""
    game = get_game_or_404(db, game_id, lock=True)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is cancelled")
    if game.starts_at <= datetime.now(UTC):
        raise ConflictError("Game has already started")
    signup = db.scalar(
        select(Signup).where(
            Signup.game_id == game.id,
            Signup.user_id == user_id,
            Signup.status == SignupStatus.JOINED,
        )
    )
    if signup is None:
        raise NotFoundError("That player is not in this game")
    signup.status = SignupStatus.REMOVED
    if game.status == GameStatus.FULL:
        game.status = GameStatus.OPEN
    db.commit()
    return game_detail(db, game.id, user)


# ---------- after the game ----------
# Attendance marking written with AI assistance (Claude)


@router.post("/{game_id}/attendance", response_model=GameDetailOut)
def mark_attendance(
    game_id: int, body: AttendanceIn, db: DbDep, user: CurrentUser
) -> GameDetailOut:
    """Host records who showed up. Only after kickoff and within the marking window; marks can
    be changed inside the window. The first mark sets the game to played, and every marked
    player's reputation is recomputed."""
    game = get_game_or_404(db, game_id, lock=True)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise ConflictError("Game is cancelled")
    now = datetime.now(UTC)
    if now < game.starts_at:
        raise ConflictError("Game has not started yet")
    if now > game.starts_at + timedelta(days=MARK_WINDOW_DAYS):
        raise ConflictError(
            f"Attendance can only be marked within {MARK_WINDOW_DAYS} days of kickoff"
        )

    roster = set(
        db.scalars(
            select(Signup.user_id).where(
                Signup.game_id == game.id, Signup.status == SignupStatus.JOINED
            )
        )
    )
    strangers = sorted(m.user_id for m in body.marks if m.user_id not in roster)
    if strangers:
        raise UnprocessableError("Not on the roster: " + ", ".join(map(str, strangers)))

    existing = {
        a.user_id: a for a in db.scalars(select(Attendance).where(Attendance.game_id == game.id))
    }
    marked_ids = [m.user_id for m in body.marks]
    players = {p.id: p for p in db.scalars(select(User).where(User.id.in_(marked_ids)))}
    rows: dict[int, Attendance] = {}
    for mark in body.marks:
        row = existing.get(mark.user_id)
        if row is None:
            row = Attendance(
                game_id=game.id,
                user_id=mark.user_id,
                showed_up=mark.showed_up,
                marked_by=user.id,
                marked_at=now,
                reputation_before=players[mark.user_id].reputation,
            )
            db.add(row)
        else:
            row.showed_up = mark.showed_up
            row.marked_by = user.id
            row.marked_at = now
        rows[mark.user_id] = row
    game.status = GameStatus.PLAYED
    db.flush()
    for user_id, row in rows.items():
        row.reputation_after = recompute(db, players[user_id])
    db.commit()
    return game_detail(db, game.id, user)
